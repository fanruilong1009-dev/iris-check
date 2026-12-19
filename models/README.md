# 本地模型来源

[Worldcoin Foundation · Iris Semantic Segmentation](https://huggingface.co/Worldcoin/iris-semantic-segmentation/tree/e6c8fbb8e2e7e024a58818530a6e3ae5c005f47a) 的 iris_semseg_upp_scse_mobilenetv2.onnx 原样更名为 iris.onnx，按 [MIT 许可](LICENSE-MIT.md) 附带。SHA-256 为 `1228a1c760791749fceeedf9322e24f098aac80234368e1beee156e1e8fa57e7`。程序加载前校验。

该模型是面向红外眼图的 UNet++，编码器为 MobileNetV2。灰度输入缩放至 640×480，复制为三通道并标准化。眼球、虹膜、瞳孔和睫毛四个输出通道分别按 0.5 二值化。未重新训练，未使用用户照片微调。
