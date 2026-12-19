# 本地模型来源

[Worldcoin Foundation · Iris Semantic Segmentation](https://huggingface.co/Worldcoin/iris-semantic-segmentation/tree/e6c8fbb8e2e7e024a58818530a6e3ae5c005f47a) 的 iris_semseg_upp_scse_mobilenetv2.onnx 为上游原文件，按 [MIT 许可](LICENSE-MIT.md) 附带。上游 SHA-256 为 `1228a1c760791749fceeedf9322e24f098aac80234368e1beee156e1e8fa57e7`。v0.4 使用 ONNX 1.24.0 将输入及输出的空间维度改为动态，保留原始权重。随包 models/iris.onnx 的 SHA-256 为 `3cc14fc21bb019eb3f1a70db961e35ad8f7f1513e5016b89959aae5ea9b3198d`，程序加载前校验。

可在单独环境用上游文件复现，不需要在客户端安装 onnx。

```python
import onnx
model = onnx.load("iris_semseg_upp_scse_mobilenetv2.onnx")
for node in [*model.graph.input, *model.graph.output]:
    for dim, name in zip(node.type.tensor_type.shape.dim[-2:], ("height", "width")):
        dim.dim_param = name
onnx.checker.check_model(model)
onnx.save(model, "iris.onnx")
```


该模型是面向红外眼图的 UNet++，编码器为 MobileNetV2。灰度输入缩放至 640×480 或 416×320，复制为三通道并标准化。眼球、虹膜、瞳孔和睫毛四个输出通道分别按 0.5 二值化。未重新训练，未使用用户照片微调。
