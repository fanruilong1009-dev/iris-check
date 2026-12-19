# Windows x64 安装版与便携版

MSI 安装和故障恢复请先读 [用户指南](../../docs/guide.md)。使用便携版时只需要 IrisCheck-1.0.0-rc.1-win-x64.zip。完整解压至较短的本机路径，例如 D:\Apps，保持 IrisCheck.exe 及其同级目录在一起。安装包不含真实虹膜图及用户模板。程序不注册服务、不请求管理员权限、不更改登录选项。无代码签名，部署前请核对归档的 SHA-256。遇到安全策略拦截时请联系管理员。

## 构建

使用 Python 3.12 和 Zig 0.13.0，将 zig 放入 PATH。在项目根目录执行以下命令。建议将下载缓存和构建目录放在仓库外部，避免误上传。

```sh
python windows/portable/fetch.py ../iris-cache
python windows/portable/build.py ../iris-cache ../iris-build
```

fetch.py 从 python.org 和 PyPI 获取固定版本，build.py 在解包前再次核对 deps.sha256。使用全新输出目录。Zig 交叉编译 Unicode 图形启动器，模型与已筛选的 Windows 二进制依赖以独立文件随包分发。Python 的 ._pth 只加入相对于内置运行时的固定目录，忽略外部 PYTHONPATH。源代码和第三方组件说明保留在便携目录。

## MSI 安装程序

先按上文生成 ZIP，再用 Debian 13 的 wixl 0.106 生成当前用户的 Windows Installer 安装包。生成器按文件相对路径分配组件 ID，产品为 RC1 专用。MSI 数字版本为 1.0.0，发布标识为 1.0.0-rc.1。新版本打包时应更换产品标识并明确升级策略。请勿使用不同内容覆盖同一发布版本。

```sh
python windows/portable/installer.py ../iris-build/IrisCheck-1.0.0-rc.1-win-x64.zip ../iris-build/IrisCheck-1.0.0-rc.1-win-x64.msi
```

MSI 含内置 CAB，安装至当前用户的 Programs 目录，并注册开始菜单快捷方式。为适配安装包代码页，中文使用说明改名为 README-zh.txt。可在安装后用独立 Python 运行 `python windows/portable/verify.py 对应的便携ZIP 已安装程序目录`，逐个比对全部文件。该检查面向全新安装目录，不读档案目录。

## 验证

在 Windows PowerShell 中进入解压后的 IrisCheck 文件夹。以下自检会运行合成演示、精度统计、三轮录入状态检查、30 帧评测、重试限制、AI 快速录入、随机动作比对及返回首页，模拟设备断开，并在临时目录测试 DPAPI。自检不会打开真实摄像头。第一条命令的退出码为 0 表示通过。

```powershell
(Start-Process -FilePath .\IrisCheck.exe -ArgumentList '--self-test' -Wait -PassThru).ExitCode
.\runtime\python.exe -IB -X utf8 .\scripts\test_device.py -v
.\runtime\python.exe -IB -X utf8 .\scripts\test_vault.py -v
```

需要详细的演示诊断时可运行 ` .\runtime\python.exe -IB -X utf8 .\scripts\test_desktop.py `。测试版在 Linux 离屏环境和 Wine 10 的 Windows x64 运行环境做过模拟验证，Wine 测试机加装了微软 UCRT。原生 Windows 10/11 的真实摄像头、显示缩放、系统权限以及不同用户的 DPAPI 隔离仍需实机验证。

## 离线图片评测

首页的“精度评测”支持合成样本和本地 CSV。也可在解压后的 IrisCheck 目录运行以下命令。使用真实授权样本时请预先选择实验阈值。详见源码包的 docs/evaluation.md。

```powershell
.\runtime\python.exe -IB -X utf8 .\scripts\evaluate.py --demo --threshold 0.25
```
