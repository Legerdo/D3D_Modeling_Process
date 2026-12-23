"""격리한 Python에서 검증된 NumPy 또는 WebGPU 해석기만 호출한다."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.base import ROOT, read, write, sha, safe, need
from scripts.environment import use_library
from scripts.cloth.runtime import selected, lock


def solve(folder, device):
    need(device in ("cpu", "webgpu"), "의상 장치 오류")
    lib = selected(device == "webgpu")
    use_library()
    import numpy as np
    from scripts.cloth import data
    from scripts.deform.metrics import lengths
    sys.path.insert(0, str(lib))
    from nedo_solver.config import PhysicsConfig, Material, SolverConfig
    from nedo_solver.model import build_model
    from nedo_solver.solver import Solver, State
    if device == "webgpu":
        sys.path.insert(0, str(lib.parent / "gpu"))
        import wgpu
        wgpu.gpu.request_adapter_sync(power_preference="high-performance")
        from nedo_solver.gpu import GpuSolver as Solver

    path = safe(folder, "input.npz", file=True)
    sample = data.read_input(path)
    job = data.options(**read(folder, "options.json"))
    guide, body = data.y_up(sample["guide"]), data.y_up(sample["collider"])
    pins, faces = sample["pinned"], sample["triangles"].astype(np.int32)
    fps, sub = int(sample["fps"]), job["substeps"]
    dt = 1. / (fps * sub)
    need(0 < dt <= .01, "한 계산 간격이 1/100초 이하가 되도록 substeps를 늘리세요.")
    cfg = SolverConfig(iterations=job["iterations"])
    material = Material(**job["material"])
    rest = guide[0]
    model = build_model(rest, faces, material, PhysicsConfig(dt=dt, body_contact_radius=job["contact_mm"]/1000.),
                        pinned=pins, filter_rings=cfg.filter_rings)
    with np.load(safe(lib, "nedo_solver/weights/2026-12-05.npz", file=True), allow_pickle=False) as packet:
        weights = dict(packet)
    start = time.perf_counter()
    solver = Solver(model, weights, sample["body_triangles"].astype(np.int32), body[0], cfg)
    label = solver.describe() if device == "webgpu" else "NumPy CPU"
    state = State(rest.copy(), np.zeros_like(rest))
    previous = body[0]
    cache = [rest.copy()]
    trace = []
    edges = data.check(sample)
    original = lengths(rest, edges)
    targets = guide[:, pins]
    for i in range(1, len(guide)):
        for step in range(1, sub+1):
            t = np.float32(step / sub)
            current = body[i-1] * (1-t) + body[i] * t
            pinned = targets[i-1] * (1-t) + targets[i] * t
            solver.step(state, previous, current, pins=pinned)
            previous = current
        xyz = solver.positions(state) if device == "webgpu" else state.positions
        need(xyz.shape == rest.shape and np.isfinite(xyz).all(), f"의상 발산 {i}")
        cache.append(xyz.copy())
        ratio = lengths(xyz, edges) / original
        trace.append({"frame":i+1, "seconds":i/fps, "min":float(ratio.min()),
                      "p99":float(np.quantile(ratio, .99)), "max":float(ratio.max())})
    result = data.z_up(np.stack(cache))
    err = float(np.max(np.linalg.norm(result[:, pins] - sample["guide"][:, pins], axis=-1))*1000)
    need(err < .02, "의상 고정점 경로가 다릅니다.")
    output = folder / "cloth.npz"
    with output.open("xb") as out:
        np.savez_compressed(out, positions=result, triangles=faces, fps=fps, times=np.arange(len(result))/fps)
    write(folder / "result.json", dict(backend=label, commit=lock()["commit"], source=sha(path),
          version=lock()["release"], options=job, sha256=sha(output), seconds=time.perf_counter()-start,
          frames=len(result), steps=state.frame, fps=fps, vertices=len(rest), pinned=int(pins.sum()),
          max_pin_mm=err, max_free_mm=float(np.linalg.norm(result[:, ~pins]-sample["guide"][:, ~pins],axis=-1).max()*1000),
          trajectory=trace))


if __name__ == "__main__":
    solve(safe(ROOT, sys.argv[1]), sys.argv[2])
