"""本机模拟扫描。输入文件只读，选择的路径和影像均不写入源码目录。"""

import argparse
import gzip
import hashlib
from pathlib import Path
import webbrowser

# app 在加载 NumPy 之前设置推理线程数，沿用原版 GUI 的初始化顺序。
from scan_agent.app import App, PAGES, ROOT, WEB
from scan_agent.scanner import HERE, Visit, checked, read
from abc_eval import pyramid
import nibabel as nib
import numpy as np


TEMPLATE = ROOT / "data/atlas/T1w.nii.gz"
COMMANDS = ROOT / "abc_eval/manifests/commands.json"


def check_assets():
    models = ROOT / "abc_eval/models"
    files = [
        *PAGES.values(), WEB / "index.html", TEMPLATE, COMMANDS, HERE / "masks.json",
        models / "fit.json", models / "cnn/cnn.json", models / "cnn/portable.npz",
        *(models / f"{c}_appearance.npz" for c in ("T1", "PD", "T2")),
    ]
    missing = [str(p) for p in files if not p.is_file() or not p.stat().st_size]
    if missing:
        raise ValueError("缺少演示资源或文件为空\n" + "\n".join(missing))
    # 与原有 python -m abc_eval.pyramid 使用相同的生成和冻结规则。
    index = pyramid.DST / "index.json"
    if not index.exists():
        print("首次运行，正在从随附模型和模板生成多尺度缓存，约需 370 MB 空间。", flush=True)
        pyramid.make()
    for name in read(index)["files"]:
        array = ROOT / name
        if not array.is_file() or not array.stat().st_size:
            raise ValueError(f"缓存索引存在但文件缺失。请在全新解压的目录重新运行。缺失文件 {name}")


def check_header(path):
    if not path.is_file() or not path.name.lower().endswith((".nii", ".nii.gz")):
        raise ValueError(f"需要本地 .nii 或 .nii.gz 文件，收到 {path}")
    image = nib.load(path)
    if len(image.shape) != 3 or min(image.shape) <= 1 or image.get_data_dtype().kind not in "iuf":
        raise ValueError(f"{path.name} 应为单个三维标量全脑体数据，实际形状为 {image.shape}")
    if image.header.get_xyzt_units()[0] != "mm":
        raise ValueError(f"{path.name} 的 NIfTI 空间单位必须为 mm")
    if not np.isfinite(image.affine).all() or np.linalg.matrix_rank(image.affine) != 4:
        raise ValueError(f"{path.name} 的仿射矩阵无效")
    origin = np.linalg.inv(image.affine)[:3, 3]
    if (origin < 0).any() or (origin >= image.shape).any():
        raise ValueError(f"{path.name} 的物理原点位于影像外，无法在原点取得有效的三张定位像")


def sources(args):
    if args.source_root is None:
        if args.atlas_demo:
            print("模板自测仅用于演示流程。输入与配准参考共用图谱，不能用于评价泛化能力。")
            path = TEMPLATE
        else:
            path = args.image.expanduser().resolve(strict=True)
        check_header(path)
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        return [(path, digest)]

    # 始终使用随源码附带的白名单。外部数据目录只提供影像。
    base = args.source_root.expanduser().resolve(strict=True)
    entries = read(HERE / "inputs.json")
    inputs = []
    for row in entries:
        path = (base / row["location"]).resolve()
        if base not in path.parents:
            raise ValueError("影像路径超出指定数据目录")
        if not path.is_file():
            continue
        stat = path.stat()
        checked(path, row["sha256"], stat.st_mtime_ns, stat.st_size)
        check_header(path)
        inputs.append((path, row["sha256"]))
    if not inputs:
        raise ValueError("未找到清单中的影像。请指定包含 abc_eval/data 的 scout-lab 目录，或改用 --image。")
    print(f"清单中已有 {len(inputs)}/{len(entries)} 份影像，均通过 SHA-256 校验。")
    return inputs


def smoke(source):
    # 用已保存的丘脑图谱规划隔离语义模型的随机性。只检查输出契约，不计入实验。
    plan = read(COMMANDS)["thalamus"]["plan"]
    visit = Visit(source, np.random.default_rng(3108392))
    scout = visit.localize()
    if len(scout["images"]) != 3 or len(scout["frames"]) != 3:
        raise ValueError("三张定位像或对应几何信息不完整")
    result = visit.prescribe(plan)
    stack = result["stack"]
    if (stack["registration"], stack["strategy"]) != ("B", "C"):
        raise ValueError("预期使用配准 B 和规划 C")
    preview = visit.scan(result["ticket"])
    image = nib.Nifti1Image.from_bytes(gzip.decompress(visit.nifti(result["ticket"])))
    if image.shape != tuple(stack["matrixColumnsRowsSlices"]) or len(preview) != np.prod(image.shape):
        raise ValueError("输出矩阵尺寸与规划不符")
    if (image.header.get_xyzt_units()[0] != "mm"
            or not np.allclose(image.affine, stack["voxelColumnRowLayerToScannerRAS"], atol=1e-4)
            or not np.isfinite(np.asanyarray(image.dataobj)).all()):
        raise ValueError("NIfTI 空间单位、坐标或信号异常")
    print(f"三片定位、配准 B、规划 C、模拟扫描和 NIfTI 回读通过。输出尺寸 {image.shape}，单位 mm。")
    if stack["review"]:
        print("模型提示此规划需要人工复核。")


def main():
    parser = argparse.ArgumentParser(description="使用本地 T1 全脑影像启动 MRI 模拟器，默认离线。")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--image", type=Path, help="单份三维 .nii 或 .nii.gz，单位 mm，物理原点靠近脑中心")
    group.add_argument("--source-root", type=Path, help="含原有 abc_eval/data 的 scout-lab 目录")
    group.add_argument("--atlas-demo", action="store_true", help="用随附标准模板自测，不需要受试者数据")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="检查本地资源和输入文件头后退出")
    mode.add_argument("--smoke", action="store_true", help="用首份影像执行一次固定规划自检后退出")
    parser.add_argument("--port", type=int, default=0, help="本机服务端口，默认自动选择")
    parser.add_argument("--no-open", action="store_true", help="不自动打开浏览器")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("端口应在 0 至 65535 之间")
    try:
        check_assets()
        inputs = sources(args)
        print(f"演示资源与 {len(inputs)} 份输入文件头检查通过。", flush=True)
        if args.check:
            return
        if args.smoke:
            smoke(inputs[0])
            return
        with App(args.port, inputs=inputs) as server:
            url = "http://" + server.host + "/"
            print(f"在浏览器打开 {url}   按 Ctrl+C 停止服务。", flush=True)
            if not args.no_open:
                webbrowser.open(url)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except AssertionError:
        parser.exit(1, "模型或模板与配套元数据不符，请检查文件是否完整。\n")
    except (OSError, ValueError, RuntimeError, nib.filebasedimages.ImageFileError) as exc:
        parser.exit(1, f"演示未完成。{exc}\n")


if __name__ == "__main__":
    main()
