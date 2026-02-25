from modelscope import snapshot_download

model_dir = snapshot_download(
    model_id='opendatalab/pdf-extract-kit-1.0',
    cache_dir='./pdf-extract-kit-1.0'
)
print(model_dir)