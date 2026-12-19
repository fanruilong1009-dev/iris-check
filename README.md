# Iris Check 1.0 RC1 · Windows 发布候选版

普通笔记本摄像头能拍清虹膜吗？这个本地实验把图片质检、Windows 设备检查和摄像头采集整合进一个可安装的 [Skill](SKILL.md)。

**仅供实验。** 动作挑战只检查可见动作，无法可靠防止重放或视频注入，不提供 Windows 锁屏解锁。汉明距离越小，两个样本的纹理越接近。它无法直接说明两张照片来自同一个人。

## 下载

[下载 RC1 源码 ZIP](https://github.com/fanruilong1009-dev/iris-check/archive/refs/tags/v1.0.0-rc.1.zip) · [中文使用指南](docs/guide.md) · [Skill 安装与使用](SKILL.md)

本次 GitHub 预发布提供源码、Skill、离线模型及构建脚本。预编译 MSI 和便携 ZIP 暂未附上。可参考 [构建说明](windows/portable/README.md) 自行打包。

## 从源码运行

在 Windows x64 上安装 Python 3.12，完整解压源码，在含 SKILL.md 的项目目录打开 PowerShell。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-camera.txt
.\.venv\Scripts\python.exe scripts\desktop.py
```

## 使用已构建的 Windows 客户端

支持 Windows 10/11 x64。选择当前用户安装版 **IrisCheck-1.0.0-rc.1-win-x64.msi** 或便携 ZIP。程序未签名，安装前请核对来源与 SHA256SUMS.txt。详见 [完整指南](docs/guide.md) 和 [候选版说明](RELEASE-v1.0.0-rc.1.md)。

1. 从开始菜单打开 Iris Check 1.0 RC1，或在解压后的文件夹运行 IrisCheck.exe。首页默认不开摄像头。
2. 在“设备诊断”中点击“检查运行环境”。需要验证摄像头时再单独选择设备并点“打开摄像头检测”。此操作只检查取帧及驱动反馈。
3. 想先体验流程时选“开始演示”，按 E 录入，按 C 比对。实拍请先读 [隐私和存储说明](docs/profiles.md)，按 B 检查画面质量。
4. 相机断开后可在采集窗口重连，未完成的录入将丢弃。本机档案打不开时可重试或进入独立演示。卸载 MSI 保留本地档案。

![运行环境检查，Linux 离屏演示](docs/diagnostics.png)

## 三轮录入与精度评测

默认仍可按一次 **E** 录入。要检查重复采集的稳定性，请勾选“三轮录入”，每轮重新取景并按 **E**。通过一致性检查后只保存一个模板。录入结果显示最大轮间距离与有效角度列数。旧模板不需要转换。详见 [录入和模板管理](docs/profiles.md)。

![三轮录入的合成演示](docs/multi.png)

首页“精度评测”可用程序生成的样本测试流程，或使用获授权的本地 CSV。输入实验阈值后查看误接受率 FAR、误拒绝率 FRR 以及各自的分母。可复制汇总 JSON，评测不读写档案和历史。示例阈值 0.25 未经真人校准。详见 [清单与统计方法](docs/evaluation.md)。

![合成演示结果，不能代表真人准确率](docs/trials.png)

## 普通高清摄像头适配

首页可请求自动对焦，实际取帧尺寸和驱动反馈显示在采集窗口顶部。新增弱光补偿、经典自动模式连续定位和实拍补采。点“开始演示”再点“模拟弱光”，可以在不启动摄像头的情况下比较补偿效果。详见 [设备调试与合成测试](docs/camera.md)。

![合成弱光下的设备评测](docs/dim.png)

## 先测摄像头，再决定是否录入

点击“使用摄像头”，等画面稳定后按 **B**。程序会统计 30 帧的输入分辨率、预览帧率、处理耗时中位数、P95 和质检通过帧数。无需创建模板。按“复制报告”可复制上述指标、模式、对焦状态和弱光补偿情况。参见 [实测方法](docs/profiles.md#设备评测)。

“模板管理”会检查已录入的模板能否解密及编码是否有效。“隐私与安全”显示重试状态和历史条数，可经确认关闭记录并清空所有档案的历史。实拍比对连续失败 5 次后，该档案暂停比对 60 秒。

## 本地档案

首页支持切换档案、管理六个模板位置以及按用户清空历史。在设置中心可指定默认摄像头、算法、眼别和性能栏。历史记录默认关闭。档案共用当前 Windows 账户，模板和历史正文用 DPAPI 加密，昵称和设置为明文。旧版模板保留在默认用户名下。详见 [数据与升级说明](docs/profiles.md) 和 [发布说明](RELEASE-v1.0.0-rc.1.md)。

## Windows 10 / 11 x64 便携客户端

若已有 IrisCheck-1.0.0-rc.1-win-x64.zip，完整解压后双击 **IrisCheck.exe**。无需另装 Python 或在线下载模型。点击“开始演示”后按 E 录入，再按 L 体验动作挑战。演示不访问摄像头。关闭采集窗口返回首页，选择设备编号后点“使用摄像头”进行实拍。关闭首页退出程序。

便携版未签名，请核对随附校验值。源码包不含 EXE。参见 [构建与自检](windows/portable/README.md)。

![便携客户端首页](docs/home.png)

![合成眼图演示，界面展示定位、三项质量指标和融合结果](docs/demo.png)

## 动作比对和 AI 快速模式

![合成演示中的随机动作提示](docs/action.png)

按 **E** 录入，再按 **L** 开始随机四步挑战。动作完成后重新采集并检查前后纹理一致性，再显示与参考模板的距离。普通 **C** 比对不检查动作。详见 [操作、测试及限制](docs/challenge.md)。

“AI 快速 · 单眼居中”使用 416×320 分割。在同组 7 张可见光样例中，标准模式和快速模式的分割中位耗时分别为 766.4 和 312.8 毫秒。实际速度随硬件变化。标准 AI、快速 AI 和经典模式的模板分开保存。单图和评测命令可用 `--engine fast`。

## Windows 源码运行方式

使用完整首页请在独立环境中安装 requirements-camera.txt 并运行 `python scripts/desktop.py`。下列旧版快捷入口直接启动采集窗口，仅使用默认档案。

1. 安装 64 位 Python 3.12 和 py 启动器。将项目 ZIP 解压至可写目录，首次启动需联网安装依赖。
2. 先双击 `windows/Demo.cmd`。在预览右上角选择“AI 分割 · 单眼居中”，点“录入”，等进度条走完，再点“比对”。演示只使用程序生成的眼图，不打开摄像头，模板随窗口关闭而清除。
3. 需要实拍时关闭演示，双击 `windows/Camera.cmd`。选择本人左眼或右眼，让画面里只出现一只眼，经典模式检查两道绿色圆环，AI 模式检查绿色区域是否覆盖虹膜。自动定位不准时选“手动居中”。
4. 按 E 录入，移开再重新对准同一只眼，按 L 动作比对或按 C 普通比对。采集中按 Esc 取消，空闲时按 Esc 退出。

实拍模板由当前 Windows 用户的 DPAPI 保护。见 [设备检查、隐私及常见问题](windows/README.md)。不需要摄像头时也可以在 Linux 或 macOS 虚拟环境内安装 `requirements-camera.txt`，运行 `python scripts/camera.py --demo`。

## 本地 AI 分割

自带 [Open Iris 预训练模型](models/README.md)，无需另行下载权重。默认仍采用经典算法。选择 AI 时，将一只眼放在画面中央，程序取中央最多 960×720 像素，经 ONNX Runtime 在 CPU 上推理。绿色叠层显示排除瞳孔、睫毛及极暗极亮像素后的候选虹膜区域，实际编码会继续筛选两侧可用角度。AI 初采 7 帧，实拍合格帧不足时最多采 14 帧，至少需要 3 帧一致。切换算法后需分别录入。

在 7 张公开可见光照片的粗标注上，平均 IoU 为 0.861，单张分割耗时中位数为 690 毫秒。模型主要使用红外图训练，普通高清摄像头可能较慢或定位失败。详见 [实验报告与本地验证方法](docs/evaluation.md)。

安装 requirements-camera.txt 后，可运行 `python scripts/iris.py quality eye.png --engine ai`。录入和比对也需指定相同的引擎和独立的模板路径。

## 经典模式如何选择和融合画面

- **定位** 优先在上帧位置附近重新检测。需要全图搜索时，检查最多三个近圆候选区域，再回到中央取景。每帧都在原始分辨率检查瞳孔和虹膜外缘。眼别由用户指定。
- **质检** 虹膜直径至少 160 像素。按纹理对比度、两侧有效角度占比和虹膜环带内灰度处于 30 至 235 的像素比例评分，权重依次为 45%、35%、20%。分数只用于本次选帧，低质画面显示重拍提示。
- **融合** 初采 30 帧，实拍合格帧不足时最多采 60 帧，选最多 7 帧进行旋转对齐。至少 3 帧且超过候选半数与参考帧距离不超过 0.28，才继续处理。每列至少 3 帧可见且占多数才参与投票。稳定列不足 150 时拒绝整轮。0.28 是实验性帧间一致性参数，不能用作身份阈值。
- **限制** 深色虹膜、眼镜反光和近距离失焦都可能导致失败。多帧融合无法防止重放，也无法恢复摄像头未捕捉到的细节。请勿使用强光照眼。

## 图片与 Skill

将解压后的项目文件夹命名为 iris-check 并放到客户端的技能目录，例如 ~/.agents/skills/iris-check。也可以独立运行命令行工具。请在独立 Python 虚拟环境中执行以下命令。

```sh
python -m pip install -r requirements.txt
python scripts/test_iris.py
python scripts/iris.py quality eye.png
```

[图片录入和比对说明](SKILL.md) 包含 AES-256-GCM 密钥管理示例。命令行模板与 Windows 摄像头模板各自独立。

## 验证范围

命令行合成测试覆盖同图、旋转、不同纹理、模糊、模板篡改、眼别错误与重复录入。桌面版另有离轴定位、反光、遮挡掩码、离群帧、采集取消和演示比对测试。

```sh
python -m pip install -r requirements-camera.txt
python scripts/test_scan.py
python scripts/test_ai.py
python scripts/test_challenge.py
python scripts/test_device.py
python scripts/test_ui.py
python scripts/test_desktop.py
python scripts/test_vault.py
python scripts/test_evaluate.py
python scripts/evaluate.py --demo --threshold 0.25
python scripts/eval_capture.py
```

尚未测量真人误接受率和误拒绝率，Windows 摄像头与 DPAPI 仍待实机验证。设备测试会模拟摄像头断开，仅在 Windows 上额外执行临时目录内的 DPAPI 读写测试。

请只处理获得授权的样本。反馈时请提供设备型号、分辨率和错误文字，勿上传眼部照片、模板、密钥或登录凭据。
