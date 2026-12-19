---
name: iris-check
description: 对经授权的单眼近照做本地虹膜质检、加密录入和一对一距离比对。检查 Windows 10/11 生物识别设备并引导配置 Windows Hello 登录，禁止直接授权开锁。
---

# 虹膜比对

仅处理本人或明确授权的样本。默认执行 quality。仅在用户明确要求保存且指定眼别后执行 enroll。使用受信任的本地环境，避免向聊天、日志或云端传输照片、密钥和模板。先检查脚本依赖。路径相对本目录。

## Windows 便携客户端 v0.6

已有 Windows x64 便携包时，完整解压后运行 IrisCheck.exe。首页默认不开启摄像头。演示选“开始演示”，实拍由本人选择设备编号并点“使用摄像头”。不需要安装 Python。见 [便携版说明](windows/portable/README.md)。源码方式如下。

演示时优先使用 windows/Demo.cmd，合成眼图完全在内存中处理。用户需要实拍时使用 windows/Camera.cmd，确认选对本人左右眼，优先自动定位，必要时改用手动居中。让本人按 E 录入、C 普通比对、L 动作比对、Esc 取消。经典模式每轮 30 帧，最多融合 7 帧。选择标准 AI 或 AI 快速时每轮 7 帧，使用独立模板。质量分仅用于排序，禁止将其解读为身份可信度。操作与模板撤销见 [Windows 指南](windows/README.md)。

## Windows 电脑解锁

用户要求 Windows 登录时，先阅读 [Windows 指南](windows/README.md)。仅在目标 Windows 电脑本地运行 windows/Check-Hello.ps1，用户要配置时可加 -OpenSettings。直接双击 windows/Setup.cmd 也可检查并打开设置。此流程无需 Python 或图片。设备列表仅供排查，不能据此认定支持虹膜。明确区分 Windows Hello 人脸和厂商虹膜登录。由用户在系统界面完成凭据验证和录入，禁止索取 PIN、模拟输入密码或更改安全策略。

## 本地档案

进入摄像头前核对档案、算法和眼别。默认用户兼容旧版模板，新增用户不复制已存数据。未经用户明确要求，不启用历史、不撤销模板、不删除档案或清空历史。演示不写入历史。昵称和设置为明文，同一系统账户下档案不能隔离权限。见 [本地档案指南](docs/profiles.md)。

## 动作挑战

演示按 E 再按 L，合成画面自动响应。实拍要求本人按随机方向转眼或短暂闭眼，再回正。失败时重新开始，不得把普通比对结果当动作结果。分别报告动作状态和模板距离，不以任何结果授权解锁。详见 [挑战说明](docs/challenge.md)。

## AI 分割与评测

使用 AI 时安装 requirements-camera.txt，图片命令追加 --engine ai 或 --engine fast。模型离线运行，缺失或校验失败时请明确提示，不能混用经典和 AI 模板。经授权的评测按 [实验说明](docs/evaluation.md) 执行。分割重叠率不能当作身份验证准确率。

## 本地运行

将 iris-check 整个目录放入支持 SKILL.md 的客户端技能目录，例如 ~/.agents/skills/。使用 Linux 或 macOS 和 Python 3.11 或 3.12。在本目录运行以下命令。用实际路径替换图片名。

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/test_iris.py
python scripts/iris.py quality eye.png
```

使用清晰、正视、居中的单眼 PNG/JPEG，优先使用合规近红外设备。完整保留虹膜边缘，缩放至 800×600 以内后虹膜直径至少 160 像素。眼别按被拍者自身左右填写。失败时依据错误提示重新采集。质检通过仅表示可提取纹理。

下面的示例仅用于一次性试验。使用同一终端，第二张图来自同一眼的另一次采集。示例结束后密钥丢失，模板无法再读取。
```bash
vault_dir="$(mktemp -d)"
export IRIS_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
python scripts/iris.py enroll eye.png --eye left --vault "$vault_dir/left.bin"
python scripts/iris.py compare fresh.png --eye left --vault "$vault_dir/left.bin"
unset IRIS_KEY
```

持久使用时由本机密钥管理器为每个账户的每只眼生成独立随机 32 字节密钥，每次从同一条记录向子进程注入 64 位十六进制字符串 IRIS_KEY。将 --vault 指向该账户私有目录中的固定文件。禁止把密钥写入命令行参数或与模板同存。脚本仅保存 AES-256-GCM 加密的编码和掩码，眼别和版本参与认证。录入拒绝覆盖。撤销时销毁对应密钥并清理模板与备份。输入原图由调用方管理。

## 解释与安全边界

返回半径、有效列数、纹理对比度。compare 另返回掩码汉明距离，越小越相似，不能解释为身份概率。退出码 0 表示计算成功。任何结果均禁止开锁，包括距离为零，旧照片重放也可得到零。不得将脚本接入门锁、系统登录或密钥释放逻辑。

算法假设瞳孔与虹膜近似同心圆，使用两侧纹理、双频相位编码和约 ±11° 旋转搜索。深色虹膜、斜视角、隐形眼镜、眼睑遮挡和不同设备可能导致定位错误。合成测试只验证程序流程。

实际解锁优先调用平台生物认证接口和硬件保护的密钥。若必须限定虹膜，选择支持可信采集、活体检测、会话防重放和签名验证的虹膜设备及其 SDK。录入和更换模板前验证现有凭据，限制重试并保留恢复方式。用目标设备跨日期采集授权样本，在独立人员测试集上评估误接受率、误拒绝率、无法录入率及照片和屏幕攻击，再决定是否上线。
