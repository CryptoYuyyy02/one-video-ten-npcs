# one-video-ten-npcs

**只生成 1 次 AI 视频,拆出 10 个能走路的游戏 NPC。**
**One AI video generation → 10 walking game NPCs.**

![10 NPCs walking](scene_preview.gif)

把 10 个角色排成 2×5 绿幕网格,只生成一段 5 秒视频让他们同时原地走路,
再用本仓库的脚本自动切格、抠绿、对齐,导出 10 组透明底行走动画 Sprite Sheet。
生成次数从 10 次变 1 次。

> 工作流出处: [@FranciAnjinho](https://x.com/FranciAnjinho) 的演示(经 [@BeyondTheBoxCN](https://x.com/BeyondTheBoxCN/status/2125726222848344471) 介绍)。
> 原演示只给了三段提示词、没给脚本;本仓库的后处理脚本由 Felix 独立复现并实测通过,MIT 开源。

## 完整工作流 / Workflow

### 第 1 步:生图排队(GPT Images)

给一张风格参考图,提示词:

```
Generate 10 full-body 2D characters in this style. Arrange them in a 2 × 5 grid on solid green (#00FF00). Keep them separate and fully visible.
```

### 第 2 步:一次生成全员动画(Seedance 2.0)

把网格图喂给视频模型,提示词:

```
Animate this lineup with Seedance 2.0. Make all ten walk in place. Keep the camera, positions and green background fixed. 5 seconds.
```

### 第 3 步:脚本拆分(本仓库)

```
Use Python and FFmpeg to split the grid. Remove the green, align the feet and export 10 looping PNG sprite sheets for Godot.
```

原作者的这一步只有一句话,没有脚本。本仓库 `make_sprites.py` 就是这一步的完整实现:

等距抽帧 → 自动检测绿幕框 → 2×5 切格 → 色度抠绿 + despill 去绿边 →
**最大连通域过滤**(清掉串格的邻居碎片)→ 按 alpha 框**脚底对齐** → 拼 Sprite Sheet

## 用法 / Usage

依赖:Python 3.10+、ffmpeg、`pip install -r requirements.txt`

```bash
# 绿幕段从 0 秒开始、长 5 秒(自动检测绿幕框):
python3 make_sprites.py --input walk.mp4 --start 0 --duration 5

# 已知绿幕框时显式给出 x y w h:
python3 make_sprites.py --input demo.mp4 --start 23 --duration 5 --bbox 234 100 812 608
```

输出(`output/`):

- `sheets/npc01..10_walk_13f.png` — 每人一张 13 帧横排透明 Sprite Sheet
- `sheets/npc01..10_walk.gif` — 每人一份行走预览
- `master_10x13.png` — 10×13 总表
- `report.json` — 每组画布尺寸与绿色残留检测

## 实测结果 / Verified results

用原演示视频里的绿幕段(1280×720,绿幕框 812×608)实跑:

| 项 | 结果 |
|---|---|
| 角色 | 10/10 全部切出,各 13 帧 |
| 绿色残留 | **0%**(逐组检测) |
| 单帧画布 | 约 66–114 × 132–150 px |
| 道具完整性 | 法杖、弓、面包等细道具未被抠掉 |
| 自动检测 | 绿幕框自动定位与人工标注完全一致 |

![master sprite sheet](master_10x13.png)

## 踩过的坑 / Pitfalls(原帖没说的)

1. **圆角黑边**:演示类视频的绿幕面板常带圆角黑边,四个角的角色会被黑角污染。
   脚本先把面板外圈涂成纯绿(`--border`,默认 12px)。
2. **串格**:角色走动时邻居的胳膊/衣角会切进本格。逐格只保留最大连通域才干净。
3. **分辨率**:每格实际只有约 150px 高,做小 NPC 正好,放大必糊、边缘带一点绿。
   真要生产,生图时让网格间距更大、单格分辨率更高。
4. **边缘裁切**:最外列角色个别帧会贴到面板边缘,排队时让角色离边远一点。

## License

MIT — 见 [LICENSE](LICENSE)。示例图来自原演示视频,仅用于说明管线效果。
