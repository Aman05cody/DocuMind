"""Render-shaped local budget test; not a measurement of a hosted Render instance.

Child performs genuine CPU inference, parent limits its run time to approximately
10% using POSIX stop/continue on that child alone. One BLAS thread, sampled RSS.
"""
import argparse, json, os, signal, subprocess, sys, time
from pathlib import Path

def child(path):
    import numpy as np
    import resource
    from app.workspace_api import create_app   # actual backend import footprint
    from app.postgres_store import Database
    from app.embeddings.offline import OfflineMiniLM
    t=time.perf_counter()
    m=OfflineMiniLM(path)
    probe=m.encode(["The sensor measures the water temperature.","A device records water temperature.","A chef cooks dinner."])
    assert probe[0]@probe[1]>probe[0]@probe[2]
    print(json.dumps({"phase":"startup","seconds":time.perf_counter()-t}),flush=True)
    text="water "*254
    assert len(m.tok.encode(text).ids)==256
    for n in (1,2,2):
        start=time.perf_counter();cpu=time.process_time()
        v=m.encode([text]*n)
        assert v.shape==(n,384) and np.isfinite(v).all() and np.allclose(np.linalg.norm(v,axis=1),1,atol=1e-6)
        print(json.dumps({"phase":"max_tokens","texts":n,"wall_s":time.perf_counter()-start,"cpu_s":time.process_time()-cpu,"peak_rss_mib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024}),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument("weights");p.add_argument("--out",type=Path);p.add_argument("--child",action="store_true");a=p.parse_args()
    if a.child:return child(a.weights)
    import psutil
    env={**os.environ,"OPENBLAS_NUM_THREADS":"1","OMP_NUM_THREADS":"1","MKL_NUM_THREADS":"1","RAYON_NUM_THREADS":"1","TOKENIZERS_PARALLELISM":"false"}
    # Result file is tiny, so pipe cannot fill before child exits.
    start=time.perf_counter();proc=subprocess.Popen([sys.executable,"-u","-m","tests.measure_free_cpu",a.weights,"--child"],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,env=env)
    ps=psutil.Process(proc.pid);peak=0;started=False;resume_time=0
    try:
        while proc.poll() is None:
            if time.perf_counter()-start>150:raise TimeoutError("Budget test exceeded 150 s")
            # 10ms runnable, 90ms stopped. This approximates one tenth of a core;
            # scheduling/wall overhead differs from cgroup quota.
            tick=time.perf_counter()
            os.kill(proc.pid,signal.SIGCONT)
            time.sleep(.010)
            if proc.poll() is not None:break
            os.kill(proc.pid,signal.SIGSTOP)
            rss=ps.memory_info().rss/1024**2;peak=max(peak,rss)
            if peak>400:raise MemoryError("Local RSS exceeded 400 MiB headroom gate")
            time.sleep(max(0,.1-(time.perf_counter()-tick)))
        out,err=proc.communicate(timeout=3)
        if proc.returncode:raise RuntimeError(err)
    finally:
        if proc.poll() is None:proc.kill();proc.wait()
    rows=[json.loads(line) for line in out.splitlines() if line.strip()]
    evidence={"method":"Local POSIX child ~10ms runnable/90ms stopped, single BLAS thread; approximation, not Render cgroup or hosted test",
       "elapsed_seconds":time.perf_counter()-start,"sampled_peak_rss_mib":peak,"phases":rows}
    print(json.dumps(evidence,indent=2))
    if a.out:a.out.write_text(json.dumps(evidence,indent=2)+"\n")
if __name__=="__main__":main()
