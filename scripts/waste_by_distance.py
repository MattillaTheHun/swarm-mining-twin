"""Where the waste comes from: rock dug beside ore (within 1.5 m) or away from it, on three mines and three vein widths.

Run from the repo root, 7 days per run, about 15 minutes: venv/bin/python scripts/waste_by_distance.py
"""
import sys; sys.path[:0]=['.','scripts']
import numpy as np
from concurrent.futures import ProcessPoolExecutor
from scipy.ndimage import distance_transform_edt
def one(a):
    name,seed=a
    from sim.config import SimConfig; from sim.simulation import Simulation
    import step10
    s=Simulation(SimConfig.realistic(seed=seed,ticks=7*1440,**step10.SETUPS[name][1]),record_frames=False); s.run(); m=s.mine
    ore=m.ore_mask()&~m.yard; dug=m.dug_tick>=0; d=distance_transform_edt(~ore)
    n=(dug&ore).sum(); near=(dug&~ore&(d<=1.5)).sum(); far=(dug&~ore&(d>1.5)).sum()
    late=(dug&~ore&(d>1.5)&(m.dug_tick>4*1440)).sum()
    return name,seed,'ore cells',int(n),'of',int(ore.sum()),'| waste per ore: beside ore',round(near/n,2),'away from ore',round(far/n,2),'(of which after day 4',round(late/n,2),')'
if __name__=='__main__':
    with ProcessPoolExecutor(3) as ex:
        for r in ex.map(one,[(n,s) for s in (1,2,3) for n in ('base','width_08','width_05')]): print(*r,flush=True)
