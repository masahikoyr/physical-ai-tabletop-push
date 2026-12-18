"""Lay out Japanese text and measured SVG figures with embedded Japanese fonts."""
from pathlib import Path
from tempfile import TemporaryDirectory
from lxml import html, etree
import pymupdf as pdf
from fontTools import subset
from fontTools.ttLib import TTFont


def render(html_text, output):
    root=html.fromstring(html_text)
    src=Path('/usr/share/fonts/opentype/noto')
    with TemporaryDirectory() as tmp:
        for weight in ('Regular','Bold'):
            font=TTFont(src/f'NotoSansCJK-{weight}.ttc',fontNumber=0)
            sub=subset.Subsetter(options=subset.Options(retain_gids=True))
            sub.populate(text=''.join(root.itertext())+'図時間目標誤差　0123456789 / •')
            sub.subset(font)
            font.save(Path(tmp)/f'{weight}.otf')
        fonts=pdf.Archive(tmp)
        css="""@font-face{font-family:JP;src:url(Regular.otf)}
        @font-face{font-family:JP;src:url(Bold.otf);font-weight:bold}
        *{font-family:JP;color:#19353d}body{margin:0;padding:0}
        p,h1,h2{margin:0}a{color:#00796f}"""
        doc=pdf.open()
        for section in root.xpath('//section'):
            page=doc.new_page(width=595,height=842)
            def put(x,y,w,markup,size,line=1.42,color='#19353d'):
                content=f'<div style="font-size:{size}pt;line-height:{line};color:{color}">{markup}</div>'
                bounds=pdf.Rect(x,y,x+w,834)
                free,scale=page.insert_htmlbox(bounds,content,css=css,archive=fonts,scale_low=1)
                if free<0: raise ValueError(f'Page overflow near {markup[:35]}')
                return bounds.height-free
            def svg(rect,node):
                node.set('xmlns','http://www.w3.org/2000/svg')
                viewbox=node.attrib.pop('viewbox')
                node.set('viewBox',viewbox)
                _,_,width,height=viewbox.split()
                node.set('width',width)
                node.set('height',height)
                # MuPDF SVG handles the numeric axis labels; the caption identifies the disturbance.
                for el in node.xpath('.//text'):
                    if el.text and '横ずれ' in el.text:el.text='6.2 s'
                data=etree.tostring(node,encoding='utf-8',method='xml')
                vector=pdf.open(stream=data,filetype='svg')
                figure=pdf.open(stream=vector.convert_to_pdf(),filetype='pdf')
                page.show_pdf_page(pdf.Rect(*rect),figure,0)
            y=39
            for el in section:
                tag=el.tag
                cl=el.get('class','')
                inner=lambda e: (e.text or '')+''.join(etree.tostring(c,encoding='unicode',method='html') for c in e)
                if tag=='header':
                    put(42,y,395,'<b>'+el[0].text+'</b>',9,color='#00796f')
                    put(441,y,112,el[1].text,9)
                    y+=33
                elif tag=='h1':
                    y+=put(42,y,511,'<b>'+inner(el)+'</b>',24 if len(doc)==1 else 20,1.36)+10
                elif tag=='h2':
                    y+=15
                    y+=put(42,y,511,'<b>'+inner(el)+'</b>',13)+4
                elif tag=='p':
                    if cl=='strip':
                        y+=4
                        page.draw_line((42,y),(553,y),color=(0,.47,.42),width=1.5)
                        y+=6
                    size={'caption':9.3,'refs':8.7,'lead':11.5}.get(cl,10.7)
                    y+=put(42,y,511,inner(el),size,1.48)+4
                elif cl=='frames':
                    for j,box in enumerate(el):
                        x=42+j*172
                        page.draw_rect(pdf.Rect(x,y,x+165,y+136),color=None,fill=(.94,.96,.94))
                        svg((x+3,y+2,x+162,y+101),box[0])
                        put(x+7,y+101,154,'<b>'+box[1].text+'</b>',8.9)
                        put(x+7,y+116,154,box[2].text,7.8)
                    y+=141
                elif cl=='row':
                    page.draw_line((42,y),(553,y),color=(.81,.86,.83),width=.6)
                    y+=4
                    put(42,y,65,'<b>'+el[0].text+'</b>',10,color='#00796f')
                    y+=put(114,y,439,inner(el[1]),10.4)+5
                elif tag=='table':
                    for j,row in enumerate(el.xpath('.//tr')):
                        if j in (0,3):
                            page.draw_rect(pdf.Rect(42,y,553,y+23),color=None,fill=(.91,.95,.92))
                        xs=[47,225,325,451]
                        for c,x in zip(row,xs):
                            put(x,y+4,170 if x==47 else 120,inner(c),9 if j else 8.3)
                        y+=23
                        page.draw_line((42,y),(553,y),color=(.78,.84,.81),width=.6)
                    y+=4
                elif cl=='fig':
                    put(48,y,505,inner(el[0]).replace('</b>','</b>　'),9)
                    y+=17
                    svg((42,y,553,y+140),el[1])
                    y+=143
                elif tag=='footer':
                    if y>799:raise ValueError(f'Footer overlap on page {len(doc)}: {y}')
                    page.draw_line((42,805),(553,805),color=(.76,.82,.79),width=.7)
                    put(42,810,440,el[0].text,7.8)
                    put(525,810,40,el[1].text,7.8)
        doc.set_metadata({'title':'卓上アームは、ずれた部品を押し直せるか'})
        doc.save(output,garbage=4,deflate=True)
