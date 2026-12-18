"""Small rosbag2 SQLite writer/reader for this project's two Vector3 channels.

The bag stores one observation/command pair per simulated tick. ROS CDR starts
with a 4-byte little-endian encapsulation followed by the three double fields.
"""
from pathlib import Path
import sqlite3
import struct
import tempfile
import numpy as np
import yaml

NAMES = ('/push/observation', '/push/command')
ORIGIN = 1_000_000_000
PERIOD = 100_000_000
CDR = b'\x00\x01\x00\x00'
DB = 'demonstrations_0.db3'


def write_bag(folder, episodes):
    folder.mkdir(parents=True, exist_ok=True)
    count = 0
    # Build the database in a sibling temporary file, then replace the old run.
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        db = Path(tmp)/DB
        with sqlite3.connect(db) as con:
            con.executescript('''
                CREATE TABLE topics(id INTEGER PRIMARY KEY, name TEXT NOT NULL,
                    type TEXT NOT NULL, serialization_format TEXT NOT NULL,
                    offered_qos_profiles TEXT NOT NULL);
                CREATE TABLE messages(id INTEGER PRIMARY KEY, topic_id INTEGER NOT NULL,
                    timestamp INTEGER NOT NULL, data BLOB NOT NULL);
                CREATE INDEX timestamp_idx ON messages(timestamp);
            ''')
            topics = [dict(name=n,type='geometry_msgs/msg/Vector3',serialization_format='cdr',
                           offered_qos_profiles='') for n in NAMES]
            for i,t in enumerate(topics,1):
                con.execute('INSERT INTO topics VALUES (?,?,?,?,?)',(i,*t.values()))
            for episode in episodes:
                for obs1,obs2,obs3,act1,act2 in episode:
                    stamp = ORIGIN + count*PERIOD
                    for topic,values in [(1,(obs1,obs2,obs3)),(2,(act1,act2,0.0))]:
                        con.execute('INSERT INTO messages(topic_id,timestamp,data) VALUES (?,?,?)',
                                    (topic,stamp,CDR+struct.pack('<3d',*values)))
                    count += 1
        con.close()
        info = dict(version=5,storage_identifier='sqlite3',relative_file_paths=[DB],
                    duration=dict(nanoseconds=(count-1)*PERIOD),
                    starting_time=dict(nanoseconds_since_epoch=ORIGIN),message_count=count*2,
                    topics_with_message_count=[dict(topic_metadata=t,message_count=count) for t in topics],
                    compression_format='',compression_mode='')
        info['files']=[dict(path=DB,starting_time=info['starting_time'],
                            duration=info['duration'],message_count=info['message_count'])]
        meta=Path(tmp)/'metadata.yaml'
        meta.write_text(yaml.safe_dump(dict(rosbag2_bagfile_information=info),sort_keys=False))
        db.replace(folder/DB)
        meta.replace(folder/'metadata.yaml')


def read_pairs(folder):
    with sqlite3.connect(f'file:{folder / DB}?mode=ro',uri=True) as con:
        records = con.execute('''SELECT a.timestamp,a.data,b.data FROM messages a JOIN messages b
            ON a.timestamp=b.timestamp WHERE a.topic_id=1 AND b.topic_id=2 ORDER BY a.timestamp''')
        samples=[]
        for i,(stamp,a,b) in enumerate(records):
            if a[:4]!=CDR or b[:4]!=CDR or stamp!=ORIGIN+i*PERIOD:
                raise ValueError('Invalid or unsynchronised demonstration data')
            samples.append((*struct.unpack('<3d',a[4:]),*struct.unpack('<3d',b[4:])[:2]))
    return np.array(samples)
