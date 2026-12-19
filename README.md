# Iris Check

普通笔记本摄像头能拍清虹膜吗？这个本地实验把图片质检、Windows 设备检查和摄像头采集整合进一个可安装的 [Skill](SKILL.md)。

**仅供实验。** 项目没有活体检测，无法防止照片重放，不提供 Windows 锁屏解锁。汉明距离越小，两个样本的纹理越接近。它无法直接说明两张照片来自同一个人。

## Windows 快速体验

1. [下载项目](https://github.com/fanruilong1009-dev/iris-check/archive/refs/heads/main.zip) 并解压。安装 Python 3.12 和 py 启动器。
2. 双击 `windows/Camera.cmd`。首次启动会联网安装 Python 依赖。选择本人左眼 L 或右眼 R。
3. 在柔和光线下将单眼对准圆圈。按 E 录入，再移开并重新对准，按 C 比对。每次从 10 帧里挑选通过质检且评分最高的一帧。按 Esc 退出。
4. 若反复出现 Retry，请看控制台提示。普通摄像头可能无法同时满足对焦和虹膜直径要求。

摄像头模式在内存中处理画面，用当前 Windows 用户的 DPAPI 加密模板。删除方法与权限限制见 [Windows 指南](windows/README.md)。只想检查设备和打开 Windows Hello 设置时运行 `windows/Setup.cmd`，无需 Python。

## 图片与 Skill

将解压后的项目文件夹命名为 iris-check 并放到客户端的技能目录，例如 ~/.agents/skills/iris-check。也可以独立运行命令行工具。请在独立 Python 虚拟环境中执行以下命令。

```sh
python -m pip install -r requirements.txt
python scripts/test_iris.py
python scripts/iris.py quality eye.png
```

[图片录入和比对说明](SKILL.md) 包含 AES-256-GCM 密钥管理示例。命令行模板与 Windows 摄像头模板各自独立。

## 验证范围

合成测试覆盖同图、旋转、不同纹理、模糊、模板篡改、眼别错误与重复录入。尚未测量真人误接受率和误拒绝率，Windows 摄像头与 DPAPI 仍待实机验证。

请只处理获得授权的样本。反馈时请提供设备型号、分辨率和错误文字，勿上传眼部照片、模板、密钥或登录凭据。
