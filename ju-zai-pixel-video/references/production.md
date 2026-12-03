# 制作与验收

## 跑通一集

准备 Python 3.10+、Pillow、NumPy、FFmpeg 及 ffprobe。FFmpeg 需支持 libx264、AAC、scale、overlay 和 concat demuxer。新台词的网络合成另需 edge-tts（参考环境 7.3.1，使用 WordBoundary）；提供本地台词音频也可以。字体优先从系统取中文黑体，需要指定时设置环境变量 PIXEL_CJK_FONT 为中文字体的本机路径。资源中附了由两位系列声线生成的四句样音与词时间，内置试片可离线跑。

下面从技能根目录运行，示例输出目录任选一个尚未使用的路径。工作文件放在当前视频的工作区，安装目录保持只读。

```bash
python -B scripts/make_episode.py assets/example/episode.json --offline --out /path/to/work/first-preview
python -B scripts/check_episode.py /path/to/work/first-preview/film.mp4 /path/to/work/first-preview/subtitles.srt
```

制作正片时把 example 中的 episode.json 与 scene.py 复制到该片工作区，改写两份文件。用安装技能中 scripts/make_episode.py 的实际路径运行。可加 `--voice-cache /path/to/work/voices`，纯离线使用时加 `--offline`，提前提供每句的 audio 或已合成的缓存。缓存按台词和声线生成，改镜头花不了第二遍配音的时间。字体与取景适合 16:9；用户另指定比例时重排镜头与字幕安全区，切勿简单裁左右。渲染器生成 film.mp4 和 subtitles.srt，临时帧、未完成编码自动留在临时目录处理，校验通过才发布。不要把原剧集目录打包当作依赖。

## episode.json 与分镜接口

- 根对象包括 title、subtitle、chapters，可选 visuals（默认相邻的 scene.py）。title 可用一个换行排成两行。封面默认采用系列演员和像素标题。分镜模块可实现 cover(spec, kit) 绘制与该集选题有关的封面。
- 每章给 name、music、cues。music 可选 chamber、chip、synth、quiet，或以 music_file 指向该集工作区内已获授权的背景音乐；后者按章节循环播放。内置轻配乐适合样片，成片可按情节另写动机、编曲、转场和淡入淡出。
- 每句 cue 给 speaker、text 和分镜自用的 shot。speaker 严格匹配小橙、桔哥。默认两声线分别为 zh-CN-XiaoyiNeural（+3% / +16 Hz）、zh-CN-YunxiaNeural（+5% / +13 Hz）。可用 say 专供发音，显示的仍是 text。可用 audio 指定已录制台词替代 TTS，不改变署名。所有相对音频路径以 episode.json 的目录为基准。
- 网络生成按实际词边界切字幕；若一个意群断在不合适的位置，可直接提供 `"subs":[{"at":0,"text":"第一短句。"},{"at":1.35,"text":"下一短句。"}]`。时间相对这句原始音频，首项从零起。文字拼接须和 text 对应。本地长录音提供实测 subs。lead、tail 可用秒调整停顿。
- 可以插入 `{"shot":"listen","clip":"comparison.wav","caption":"试听 · 第二遍"}`，保持插入音轨的立体声，背景乐自动静音。fx 用 `[{"p":0.62,"kind":"bell"}]` 与动作落点对齐；内置 click、paper、bell，或用 file 指定本地效果音。p 为本句总帧进度，取值大于等于 0、小于 1。
- scene.py 实现 `draw(cue, clock, kit)`，每帧返回 480×270 的 Pillow RGB 图像。clock 包含本句秒数 t、本章 chapter_t、全局 global_t、百分比 p、此刻是否在发声 speaking。用 kit.host(im, 名字, x, 脚底y, t, speaking, scale, walking) 和 kit.cat(im, x, 脚底y, t, scale) 绘制原演员，kit.font(size) 绘制像素场景内的标志。图中 y≥232 的区域会被高清字幕条覆盖。复杂题目按不同景别写各自的分镜函数，数字、动画轨迹与声音事件从同一份结果读取。
- 每秒 24 帧、音频 24 kHz，每一视频帧恰好 1000 个采样。前 24 帧同一封面、无对白。章节、可编辑 SRT、烧录字幕共享同一条整数帧时间轴。台词画面采用最近邻放大，字幕在 1920 像素宽的独立图层合成，输出 H.264 / AAC。更换渲染工具时保留这些性质。

## 验收到什么程度

自带检查会整片解码、读取宽高帧率、立体声、音画时长、封面头尾图像和 1 秒处切镜，并验证各章与 SRT 的时间边界。它不能判断演员是否说对人名、乐器是否掩盖辅音，或图上的计算是否正确。另取片头、关键动作前后、对白最密处和末章，从**最终 MP4** 抽帧、听声。看片时合上脚本，在手机大小下读出字幕，自己试答观众面对的那道题。需复算的金额、轨迹、模型输出应回到本期输入独立核算，保留一手来源。

## 给新手的术语放映页

为每个词找第一次能看清含义的镜头，写五栏：镜头 ID、原词、中文意思、片中例子、容易混淆之处。用竖线分隔，参见 [示例词表](../assets/example/glossary.psv)。每栏内避免使用分隔符。若多段用了同样的 shot，可给对应的 cue 加唯一 id，并在词表写这个 id。示例从技能根目录运行：

```bash
python -B scripts/make_glossary.py assets/example/episode.json /path/to/work/first-preview/film.mp4 /path/to/work/first-preview/subtitles.srt assets/example/glossary.psv /path/to/work/first-preview/术语放映室.html
```

工具按最终 SRT 对齐交谈，先找包含原词的那条字幕，原词只在画面出现时跳回对应镜头的开头。附来源时用 `--sources` 传入 JSON 数组，每项包含 title、url；用 `--note` 写明假设。发布时请把 HTML、MP4 和 SRT 放在同一目录，再运行工具生成相对链接。浏览器中搜索一个英文缩写及其中文释义，点击后核对播放器落点。
