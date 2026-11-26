#!/usr/bin/env python3
"""
one-video-ten-npcs — 后处理管线 / post-processing pipeline

把一段「2×5 绿幕网格里 10 个角色同时原地走路」的 AI 视频,自动拆成
10 组透明底行走动画 Sprite Sheet。

Pipeline: 等距抽帧 -> 检测绿幕框 -> 切格 -> 色度抠绿 + 去绿边 ->
          最大连通域过滤(清掉串格的邻居碎片) -> 脚底对齐 -> 拼 Sprite Sheet

用法 / Usage:
    python3 make_sprites.py --input walk.mp4 --start 0 --duration 5
    # 已知绿幕框时可显式给出(跳过自动检测):
    python3 make_sprites.py --input demo.mp4 --start 23 --duration 5 --bbox 234 100 812 608

依赖: ffmpeg / Pillow / numpy / scipy
"""
import argparse, json, os, subprocess, sys
import numpy as np
from PIL import Image
from scipy import ndimage


def extract_frame(video, t, path):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", video,
                    "-frames:v", "1", path], check=True)


def green_mask(rgb: np.ndarray) -> np.ndarray:
    r = rgb[:, :, 0].astype(int); g = rgb[:, :, 1].astype(int); b = rgb[:, :, 2].astype(int)
    return (g > 150) & (r < 120) & (b < 120) & ((g - r) > 80)


def detect_bbox(video, t_mid, tmp_dir):
    """在绿幕段中间帧上按绿色像素的外接框定位面板"""
    p = os.path.join(tmp_dir, "mid.png")
    extract_frame(video, t_mid, p)
    im = np.array(Image.open(p).convert("RGB"))
    mask = green_mask(im)
    ys, xs = np.where(mask)
    if len(xs) < 1000:
        sys.exit("自动检测失败: 这一帧里绿色像素太少,请用 --bbox 手动给出绿幕框")
    return int(xs.min()), int(ys.min()), int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)


def chroma_key(rgb: np.ndarray) -> Image.Image:
    """绿幕抠像: G 通道优势算 alpha + despill 去绿边 + 只保留最大连通域"""
    r = rgb[:, :, 0].astype(np.float32); g = rgb[:, :, 1].astype(np.float32); b = rgb[:, :, 2].astype(np.float32)
    greenness = g - np.maximum(r, b)
    alpha = np.clip((110 - greenness) / 80.0, 0, 1) * 255
    g2 = np.minimum(g, np.maximum(r, b) + 25)  # despill
    a8 = alpha.copy()
    a8[a8 < 40] = 0; a8[a8 > 215] = 255
    lab, n = ndimage.label(a8 > 0)
    if n > 1:  # 只保留最大连通域 = 本格角色本体
        sizes = ndimage.sum(a8 > 0, lab, range(1, n + 1))
        a8 = np.where(lab == 1 + int(sizes.argmax()), a8, 0)
    rr, gg, bb = r.copy(), g2.copy(), b.copy()
    zero = a8 == 0
    rr[zero] = 0; gg[zero] = 0; bb[zero] = 0
    return Image.fromarray(np.dstack([rr, gg, bb, a8]).astype(np.uint8), "RGBA")


def alpha_bbox(im: Image.Image, thr=100):
    a = np.array(im)[:, :, 3]
    ys, xs = np.where(a > thr)
    if len(xs) == 0:
        return None
    return xs.min(), ys.min(), xs.max() + 1, ys.max() + 1


def main():
    ap = argparse.ArgumentParser(description="绿幕网格视频 -> 透明 Sprite Sheet / green-screen grid video -> transparent sprite sheets")
    ap.add_argument("--input", required=True, help="输入视频 / input video")
    ap.add_argument("--start", type=float, default=0.0, help="绿幕段起始秒 / segment start (s)")
    ap.add_argument("--duration", type=float, default=5.0, help="绿幕段时长秒 / segment duration (s)")
    ap.add_argument("--bbox", type=int, nargs=4, metavar=("X", "Y", "W", "H"), help="绿幕框,省略则自动检测")
    ap.add_argument("--cols", type=int, default=5)
    ap.add_argument("--rows", type=int, default=2)
    ap.add_argument("--frames", type=int, default=13, help="每组抽多少帧 / frames per character")
    ap.add_argument("--border", type=int, default=12, help="面板圆角黑边的遮罩宽度 px")
    ap.add_argument("--out", default="output", help="输出目录 / output dir")
    args = ap.parse_args()

    os.makedirs(args.out, exist_ok=True)
    sheets_dir = os.path.join(args.out, "sheets")
    os.makedirs(sheets_dir, exist_ok=True)
    tmp_dir = os.path.join(args.out, "_frames")
    os.makedirs(tmp_dir, exist_ok=True)

    if args.bbox:
        gx, gy, gw, gh = args.bbox
    else:
        gx, gy, gw, gh = detect_bbox(args.input, args.start + args.duration / 2, tmp_dir)
    print(f"绿幕框 / green panel bbox: x={gx} y={gy} w={gw} h={gh}")

    times = [args.start + i * args.duration / args.frames for i in range(args.frames)]
    xb = [round(i * gw / args.cols) for i in range(args.cols + 1)]
    yb = [round(i * gh / args.rows) for i in range(args.rows + 1)]

    chars = {}
    for fi, t in enumerate(times):
        fp = os.path.join(tmp_dir, f"f{fi:02d}.png")
        extract_frame(args.input, t, fp)
        panel = np.array(Image.open(fp).convert("RGB").crop((gx, gy, gx + gw, gy + gh)))
        if args.border > 0:
            # 面板若带圆角黑边,先把整幅外圈涂成纯绿,免得角格角色被黑角污染
            b = args.border
            panel[:b] = (0, 244, 0); panel[-b:] = (0, 244, 0)
            panel[:, :b] = (0, 244, 0); panel[:, -b:] = (0, 244, 0)
        for r_ in range(args.rows):
            for c_ in range(args.cols):
                idx = r_ * args.cols + c_ + 1
                cell = panel[yb[r_]:yb[r_ + 1], xb[c_]:xb[c_ + 1]]
                chars.setdefault(idx, []).append(chroma_key(cell))

    report, sheets = {}, {}
    for idx, frames in sorted(chars.items()):
        boxes = [alpha_bbox(f) for f in frames]
        valid = [b for b in boxes if b]
        maxw = max(b[2] - b[0] for b in valid); maxh = max(b[3] - b[1] for b in valid)
        aligned = []
        for f, b in zip(frames, boxes):
            canvas = Image.new("RGBA", (maxw, maxh), (0, 0, 0, 0))
            if b:
                crop = f.crop(b)
                canvas.paste(crop, ((maxw - (b[2] - b[0])) // 2, maxh - (b[3] - b[1])))
            aligned.append(canvas)
        sheet = Image.new("RGBA", (maxw * args.frames, maxh), (0, 0, 0, 0))
        for i, fr in enumerate(aligned):
            sheet.paste(fr, (i * maxw, 0))
        sheet.save(os.path.join(sheets_dir, f"npc{idx:02d}_walk_{args.frames}f.png"))
        sheets[idx] = (sheet, maxw, maxh)
        gif_frames = []
        for fr in aligned:
            bg = Image.new("RGBA", fr.size, (40, 36, 32, 255)); bg.alpha_composite(fr)
            gif_frames.append(bg.convert("P", palette=Image.ADAPTIVE))
        gif_frames[0].save(os.path.join(sheets_dir, f"npc{idx:02d}_walk.gif"),
                           save_all=True, append_images=gif_frames[1:], duration=110, loop=0)
        a = np.array(sheet); fg = a[:, :, 3] > 100
        green_res = int(((a[:, :, 1].astype(int) - np.maximum(a[:, :, 0], a[:, :, 2]).astype(int) > 60) & fg).sum())
        report[idx] = {"frame_canvas": [int(maxw), int(maxh)], "sheet": list(sheet.size),
                       "green_residue_pct": round(100 * green_res / max(int(fg.sum()), 1), 2)}
        print(f"npc{idx:02d}: canvas {maxw}x{maxh}, green residue {report[idx]['green_residue_pct']}%")

    cellw = max(v[1] for v in sheets.values()); cellh = max(v[2] for v in sheets.values())
    master = Image.new("RGBA", (cellw * args.frames, cellh * len(sheets)), (0, 0, 0, 0))
    for idx, (sheet, w, h) in sheets.items():
        for i in range(args.frames):
            fr = sheet.crop((i * w, 0, (i + 1) * w, h))
            master.paste(fr, (i * cellw + (cellw - w) // 2, (idx - 1) * cellh + (cellh - h)))
    master.save(os.path.join(args.out, f"master_{len(sheets)}x{args.frames}.png"))
    with open(os.path.join(args.out, "report.json"), "w") as f:
        json.dump(report, f, indent=1, ensure_ascii=False)
    print(f"完成 / done -> {args.out} (master {master.size})")


if __name__ == "__main__":
    main()
