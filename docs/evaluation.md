# v0.3 分割实验与验证方法

## 可见光分割初测

选取 Wikimedia Commons 中 7 张单眼近照。仅比较区域，不编码或比对这些照片。按 400×300 坐标网格目视估计虹膜、瞳孔椭圆和部分眼睑多边形，保留反光，见 scripts/eval_segmentation.py。这是单次粗标，未经专家复核；样本小且不具代表性，不能外推到目标电脑、其他光照或人群。两张来自同一作者，不能按 7 人计数。

|编号|原图与署名|许可|IoU|
|---|---|---|---|
|0|[Human eye, anterior view](https://commons.wikimedia.org/wiki/File:Human_eye,_anterior_view.jpg) · Rapidreflex|CC BY-SA 4.0|0.6420|
|1|[Gray eye, Northern Italy](https://commons.wikimedia.org/wiki/File:Gray_eye,_Northern_Italy.jpg) · Martin Mystère|CC BY-SA 4.0|0.8911|
|2|[Hazel Eye HD](https://commons.wikimedia.org/wiki/File:Hazel_Eye_HD.JPG) · Rapaceone|CC BY-SA 3.0|0.8840|
|3|[A blue eye](https://commons.wikimedia.org/wiki/File:A_blue_eye.jpg) · 8thstar|见原页 GFDL 等|0.9690|
|5|[MyStrangeIris](https://commons.wikimedia.org/wiki/File:MyStrangeIris.JPG) · Epicstessie|CC BY-SA 3.0|0.9693|
|7|[Human eye close up](https://commons.wikimedia.org/wiki/File:Human_eye_close_up,_anterior_view.jpg) · Rapidreflex|CC BY-SA 4.0|0.7469|
|8|[Blue eye 2](https://commons.wikimedia.org/wiki/File:Blue_eye_2.jpg) · Chianti|Free Art License|0.9245|

原图未随包分发。将原始文件按编号命名为 0.jpg 等，运行 `python scripts/eval_segmentation.py 图片目录`。脚本对照 [原始记录](visible.json) 检查文件摘要，按 EXIF 纠正方向，转灰度并等比缩小至最大 960×720。比较眼球与虹膜交集减去瞳孔后的区域，未应用编码阶段的睫毛、反光和角度过滤。IoU 是交集除以并集，Dice 是交集两倍除以两区域面积之和。

逐图等权平均 IoU **0.8610**，Dice **0.9211**。较低的两张有明显反光。单张中位耗时 **689.9 ms**，Linux CPU 两线程，Python 3.12、OpenCV 5.1、ONNX Runtime 1.32。空图预热一次，计时含模型预处理、推理和输出缩放，不含加载、解码及编码。结果不反映身份识别准确率。

## 授权样本的本地比对

图片只放在本地独立目录。用不含姓名的编号，建立 UTF-8 清单 data.csv，每人每侧一张参考图，测试图须另一次采集。至少两人有相同侧别，避免同一视频拆帧。示例为格式示意，不含样本。

```csv
subject,eye,session,role,file
p01,left,day1,ref,a.png
p01,left,day2,probe,b.png
p02,left,day1,ref,c.png
p02,left,day2,probe,d.png
```

在独立开发集上预先选取实验阈值，测试集人员与开发集隔离。运行以下命令，替换清单路径及阈值。0.25 仅演示参数用法，未经安全校准。

```sh
python scripts/evaluate.py data.csv --threshold 0.25 --engine classic
python scripts/evaluate.py data.csv --threshold 0.25 --engine ai
```

每张测试图与同侧全部参考图比对。距离不大于阈值记为匹配。genuine.fnmr 是成功评分的本人对中未匹配的比例，impostor.fmr 是成功评分的异人对中错误匹配的比例。没有有效对时显示 null。务必同时报告 attempts、scored、unscored、参考图和测试图提取失败数。程序检查重复像素和会话编号，无法验证身份标签或实际采集日期。输出只含汇总，不写入模板。单图协议不衡量多帧流程、活体检测或系统解锁成功率。

## v0.4 分辨率对照

相同 Linux CPU 两线程、相同 7 张公开近照、相同预处理和粗标注。每种配置各预热一次、每图测量一次。只计分割环节。输出报告中包含图片摘要，可核对输入。

|配置|平均 IoU|平均 Dice|分割耗时中位数|
|---|---:|---:|---:|
|[标准 640×480](full.json)|0.8610|0.9211|766.4 ms|
|[快速 416×320](fast.json)|0.8705|0.9275|312.8 ms|

同次测试标准耗时除以快速耗时约为 2.45。也试过 384×288，平均 IoU 降至 0.7995。快速尺寸根据本组样例选取，存在选择偏差，不能据此宣称其对新照片精度更高。标准模式与 v0.3 的平均重叠指标一致。未测试笔记本实际录入时间和真人误识率。

复测命令为 `python scripts/eval_segmentation.py 图片目录` 和 `python scripts/eval_segmentation.py 图片目录 --fast`。离线授权单图比对评测可指定 `--engine fast`，不包含实时动作挑战。
