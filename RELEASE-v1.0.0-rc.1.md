# Iris Check 1.0 RC1 · Windows x64 发布候选版

这次更新包含 MSI 构建脚本、设备诊断和采集中断恢复。适合在 Windows 10/11 x64 上测试普通摄像头的近距离取景和虹膜纹理比对。程序仅供实验，不能用于 Windows 登录或锁屏解锁。

## 下载和启动

本次预发布提供源码、Skill、离线模型及测试脚本。请在下方选择 **Source code (zip)**，完整解压后按照 README 的“从源码运行”启动。此处暂未提供预编译的 MSI 或便携版附件。

[中文使用指南](https://github.com/fanruilong1009-dev/iris-check/blob/v1.0.0-rc.1/docs/guide.md) · [Windows 构建说明](https://github.com/fanruilong1009-dev/iris-check/blob/v1.0.0-rc.1/windows/portable/README.md) · [Skill 说明](https://github.com/fanruilong1009-dev/iris-check/blob/v1.0.0-rc.1/SKILL.md)

## 新功能

- 在“设备诊断”中核对系统、OpenCV、模型和 Windows DPAPI。默认环境检查不调用摄像头。需单独点击“打开摄像头检测”才能读取所选设备的三帧画面。
- 诊断结果可以手动复制，内容不含照片、模板、用户档案、设备序列号或文件路径。
- 断线后可点“重新连接”。为避免混用画面，未完成的动作、采集及三轮录入会清除，恢复后需重新开始。
- 打开档案前进行 SQLite 快速完整性检查。打不开时可选择重试、仅运行合成演示或退出。程序不自动清空损坏的数据库。

## 升级和卸载

关闭旧版本，备份 %LOCALAPPDATA%\IrisCheck 后再升级。便携版和安装版共享同一 Windows 账户的档案。安装版位于 %LOCALAPPDATA%\Programs\IrisCheck-RC1。卸载会保留模板、历史及设置。使用前建议先进入合成演示，然后在真实设备上按 B 进行 30 帧评测。

## 验证范围

在 Linux 离屏环境完成回归。Wine 10 x64 中完成 MSI 安装、开始菜单快捷方式创建、2,965 个文件逐项比对、EXE 自检、7 项设备及 7 项档案测试和卸载。卸载后快捷方式及主程序已移除，合成模板和档案库的 SHA-256 保持一致。

尚未完成原生 Windows 10/11、实体摄像头和真人跨次误识率测试。自动对焦状态来自驱动。设备能取帧并不能证明虹膜足够清晰。动作提示无法可靠防止照片重放或视频注入。请勿提交眼部照片、模板、样本清单、凭据、数据库或含个人信息的日志。
