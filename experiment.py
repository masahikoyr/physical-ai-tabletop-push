"""Generate demonstrations, fit the policy on recorded pairs, run paired trials."""
from pathlib import Path
import csv
import json
import numpy as np
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import StandardScaler
from policy import Policy
from recording import write_bag, read_pairs
from arm import TOLERANCE, rollout, teacher

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'results'
DEMO_RUNS = {(1000,"nominal"), (1001,"feedback"), (1001,"replay"), (1050,"feedback")}
FIELDS = 't_s,q1_rad,q2_rad,puck_x,puck_y,goal_x,goal_y,along_m,side_m,remaining_m,cmd_along_mps,cmd_side_mps,contact_next'.split(',')


def train():
    # Generate data first, then reload the on-disk record. No evaluation seeds enter training.
    archive = []
    for seed in range(96):
        rows, _ = rollout(seed, teacher, kick=bool(seed % 2))
        archive.append(rows[:-1, 7:12])
    folder = OUT/'demonstrations'
    write_bag(folder, archive)
    samples = read_pairs(folder)
    if not np.array_equal(samples, np.concatenate(archive)):
        raise ValueError('Training bag failed the observation/action round-trip check')
    x, y = samples[:,:3], samples[:,3:]
    scaler = StandardScaler().fit(x)
    net = MLPRegressor(hidden_layer_sizes=(32,32),activation='tanh',random_state=27,
                       learning_rate_init=0.002,batch_size=128,max_iter=180,tol=1e-6)
    net.fit(scaler.transform(x), y/0.04)
    params = dict(mean=scaler.mean_,scale=scaler.scale_)
    for i,(w,b) in enumerate(zip(net.coefs_,net.intercepts_)):
        params.update({f'w{i}':w,f'b{i}':b})
    np.savez_compressed(OUT/'policy.npz',**params)
    return len(samples), net.n_iter_


def evaluate():
    policy = Policy()
    results = []
    for seed in range(1000,1060):
        normal, open_commands = rollout(seed,policy)
        disturbed, _ = rollout(seed,policy,kick=True)
        replay, _ = rollout(seed,policy,kick=True,replay=open_commands)
        for mode,rows in [('nominal',normal),('feedback',disturbed),('replay',replay)]:
            # All 10 observations over the final second must satisfy the threshold.
            errors = rows[-10:,9]
            results.append(dict(seed=seed,mode=mode,final_mm=1000*errors[-1],
                                success=int(np.max(errors)<=TOLERANCE)))
            if (seed,mode) in DEMO_RUNS:
                np.savetxt(OUT/f'{seed}_{mode}.csv',rows,delimiter=',',header=','.join(FIELDS),
                           comments='',fmt='%.9f')
    with (OUT/'evaluation.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)
    summary = {}
    for mode in ('nominal','feedback','replay'):
        subset=[r for r in results if r['mode']==mode]
        e=[r['final_mm'] for r in subset]
        summary[mode]=dict(n=len(e),success=sum(r['success'] for r in subset),
                           median_mm=round(float(np.median(e)),2),max_mm=round(max(e),2))
    return summary


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    n, iterations = train()
    result=dict(training_pairs=n,epochs=iterations,conditions=evaluate())
    (OUT/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
