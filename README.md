# split-food-match

上下分屏 · 食物巧合对照。给一张真实的宠物（或人物）照片，配一份「长得像它」的家常食物实拍，拼成一张竖版分屏图。

一个可直接装进 AI Agent 的图像玩法 Skill：把一句口语化的玩法创意，拆成可复现的色块映射、食物选择、提示词装配与验收流程。

```text
┌─────────────────────┐
│   上屏：用户原图 54%  │  ← 逐像素不动，只参与拼合
├─────────────────────┤
│   下屏：食物实拍 46%  │  ← 色块同格位、轮廓同走向
└─────────────────────┘
```

## 三条铁律

1. **上屏不重绘**。原图一变，巧合就假了。
2. **下屏不塑形**。食物必须是现实里本来就有一整份：不拼接、不摆盘、不雕成动物形状。
3. **只求形似**。对齐包围盒长宽比、重心、延展方向；耳朵、四肢、尾巴一律不做。

## 怎么用

说清两件事就够：给哪张照片、想配什么食物。

```text
用这张猫的照片做个分屏，配一个煎蛋
```

- 不说食物也行，会按主体的底色与斑块分布自动选（白底橘斑 → 煎蛋）。
- 想换品类就说「还是这只猫，换成豆腐」——上屏原图不变。
- 想批量就说明张数，同一上屏 × 不同食物。

## 执行流程

```text
S0 判活 → S1 量色(3×3 映射) → S2 选食物 → S3 定轮廓
                                              ↓
        S6 验收拼合交付  ←  S5 打样 1 张  ←  S4 写提示词
```

关键纪律：先出 1 张再定稿；只生成下屏，不生成整张分屏图。

## 脚本

```bash
# 量主体色块：包围盒、长宽比、重心格位、格位主/次色与占比、食物候选
python3 scripts/analyze_palette.py 上屏.jpg --json palette.json

# 拼合：上屏原图 + 下屏食物图，默认 3:4 / 1290 宽 / 上屏 54%
python3 scripts/compose_split.py 成图.png 上屏.jpg 下屏.png

# 拼合时叠 3×3 网格（仅验收用，不交付）
python3 scripts/compose_split.py 验收.png 上屏.jpg 下屏.png --grid
```

依赖 Pillow：`pip3 install pillow`。

## 安装

把整个目录放进 Agent 的 user skills 目录即可，Skill 靠 `SKILL.md` 的 frontmatter 被识别：

```bash
git clone https://github.com/<你的账号>/split-food-match.git \
  "<你的 workspace>/.user_skills/split-food-match"
```

装好后直接用一句话触发，例如「用这张猫的照片做个上下分屏，配一个煎蛋」。

## 目录

```text
split-food-match/
├── SKILL.md                     玩法、触发、输入输出、步骤、模型调用、视觉规范、效果约束、异常处理
├── references/
│   ├── palette-mapping.md       3×3 映射法、颜色词典、色块→食物候选表、六种误判
│   ├── prompt-recipes.md        下屏提示词骨架、7 类食物填充分句、四条纪律、负向库
│   └── review.md                五条验收清单、参考图逐项解读、四个失败案例
├── scripts/
│   ├── analyze_palette.py       量主体色块并给出食物候选
│   └── compose_split.py         上下分屏拼合
├── assets/
│   └── layout_split_food.png    视觉基准（白猫橘斑 + 铁锅煎蛋）
├── LICENSE                      MIT（文字、脚本与结构；图片除外，见下）
└── README.md                    本文件
```

## 素材说明

`assets/layout_split_food.png` 仅作为玩法示意与视觉基准收录，不是授权图库素材。MIT 许可证覆盖本 Skill 的文字、脚本与结构，不覆盖 `assets/` 下的照片；对外分发这些照片前请自行确认权利。

## 边界

- 不做单张随手出图、纯修图、纯改字——走通用出图。
- 不做视频。
- 真人人像、名人形象、他人摄影作品的主体需确认授权；未确认改虚构同类主体。

## License

MIT。见 `LICENSE`。

