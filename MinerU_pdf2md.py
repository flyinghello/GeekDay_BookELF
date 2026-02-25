import torch
print("CUDA/GPU 可用:", torch.cuda.is_available())
print("当前 CUDA 设备:", torch.cuda.get_device_name(0) if torch.cuda.is_available() else "CPU")

import os
import subprocess
from pypdf import PdfReader

pdf_path = "./Advanced_Mordern_Algebra.pdf"
base_output = "./mineru_output_parts"
os.makedirs(base_output, exist_ok=True)

# 自动识别 PDF 页数
total_pages = len(PdfReader(pdf_path).pages)
print(f"PDF 总页数: {total_pages}")

device = "cuda"
batch_size = 600  # 可调小到 200 如果还崩
vram_gb = 40
for start in range(0, total_pages, batch_size):
    end = min(start + batch_size - 1, total_pages - 1)  # end 页（包含）
    part_dir = f"{base_output}/part_{start}_{end}"
    print(f"处理页 {start+1} 到 {end+1} ...")
    os.makedirs(part_dir, exist_ok=True)

    # 调用 mineru 命令行
    cmd = [
        "mineru",
        "-p", pdf_path,
        "-o", part_dir,
        "-b", "pipeline",
        "--start", str(start),
        "--end", str(end),
        "-d", device,
        "--vram", str(vram_gb),
    ]
    subprocess.run(cmd, check=True)