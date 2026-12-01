"""Read-only Linux resource inventory and conservative CPU budget."""
import os, math, platform, shutil, json, hashlib
from pathlib import Path

def read(path):
    try:return Path(path).read_text().strip()
    except OSError:return None

def limit_cpu(affinity,quota):
    if quota:
        try:
            q,p=quota.split();return (max(1, min(affinity, (int(q) + int(p) - 1) // int(p))) if q != 'max' and int(q) > 0 and int(p) > 0 else max(1, affinity))
        except (ValueError,ZeroDivisionError):pass
    return max(1,affinity)

def memory_values(text):
    values={}
    for line in (text or '').splitlines():
        fields=line.split()
        if len(fields)>=2 and fields[0] in ('MemTotal:','MemAvailable:'):
            try:
                n=int(fields[1])
            except ValueError:
                continue
            if n>=0:values[fields[0][:-1]]=n*1024
    return values


def memory_budget(mem,maximum,current):
    limit=int(maximum) if maximum and maximum.isascii() and maximum.isdigit() else None
    used=int(current) if current and current.isascii() and current.isdigit() else None
    available=mem.get('MemAvailable')
    if limit is not None and used is not None:
        available=min(available if available is not None else limit,max(0,limit-used))
    return limit,available


def power_sources(directory):
    batteries=[];ac=[]
    for p in sorted(Path(directory).glob('*')):
        kind=read(p/'type')
        if kind=='Battery':batteries.append({'name':p.name,'status':read(p/'status'),'percent':read(p/'capacity')})
        elif kind in ('Mains','USB','USB_C'):ac.append({'name':p.name,'online':read(p/'online')})
    return batteries,ac


def inventory(state=None):
    affinity=len(os.sched_getaffinity(0)) if hasattr(os,'sched_getaffinity') else (os.cpu_count() or 1)
    quota=read('/sys/fs/cgroup/cpu.max');budget=limit_cpu(affinity,quota)
    mem=memory_values(read('/proc/meminfo'))
    cglimit,available=memory_budget(mem,read('/sys/fs/cgroup/memory.max'),read('/sys/fs/cgroup/memory.current'))
    cpu=next((line.split(':',1)[1].strip() for line in (read('/proc/cpuinfo') or '').splitlines() if line.startswith('model name') and ':' in line),platform.processor() or platform.machine())
    batteries,ac=power_sources('/sys/class/power_supply')
    disk=Path(state or Path.home()).resolve()
    while not disk.exists():disk=disk.parent
    gpu_nodes=[p.name for p in Path('/sys/class/drm').glob('card[0-9]*') if '-' not in p.name]
    return dict(machine=platform.machine(),cpu=cpu,logical_cpus=os.cpu_count(),affinity_cpus=affinity,cgroup_cpu_max=quota,cpu_budget=budget,ram_total_bytes=mem.get('MemTotal'),ram_available_bytes=available,cgroup_memory_limit_bytes=cglimit,disk_free_bytes=shutil.disk_usage(disk).free,batteries=batteries,external_power=ac,graphics_devices=gpu_nodes,neural_backend='CPU PyTorch',scope='Linux affinity and visible cgroup v2 root limits; nested limits may differ.')

def signature(report):
    fields=('machine','cpu','affinity_cpus','cgroup_cpu_max','cpu_budget','cgroup_memory_limit_bytes')
    return hashlib.sha256(json.dumps({k:report.get(k) for k in fields},sort_keys=True).encode()).hexdigest()

def candidates(report):
    # Leave resource headroom; never benchmark >8 threads by default.
    cap=min(8,report['cpu_budget']);return sorted({1,cap,*[n for n in (2,4,6,8) if n<=cap]})
