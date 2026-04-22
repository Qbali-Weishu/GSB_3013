#!/usr/bin/env python3
import sys
sys.path.insert(0, '/Volumes/Data/PROJECT/GSB/26_4_22/3013')

from html_cleaner import chinese_char_density, is_likely_noise, extract_main_content

# 读取test_08的清理后文本
with open('/Volumes/Data/PROJECT/GSB/26_4_22/3013/test_output/test_08_no_extract.txt', 'r') as f:
    text = f.read()

# 分割段落
paragraphs = text.split('\n\n')

print("=" * 80)
print("检查所有段落的状态：")
print("=" * 80)

min_density = 0.4
min_block_size = 30

for i, para in enumerate(paragraphs):
    chinese_count, total_count, density = chinese_char_density(para)
    is_noise = is_likely_noise(para)
    is_content = (density >= min_density and total_count >= min_block_size and not is_noise)
    
    if is_content or is_noise or total_count < 10:
        status = "CONTENT" if is_content else ("NOISE" if is_noise else "SHORT")
        preview = para[:50].replace('\n', ' ') + "..." if len(para) > 50 else para.replace('\n', ' ')
        print(f"[{i:3d}] {status:8s} | 密度:{density:.2f} | 长度:{total_count:3d} | {preview}")

print("\n" + "=" * 80)
print("检查最后的标签段落：")
print("=" * 80)

# 检查最后几个段落
last_paragraphs = paragraphs[-15:]
for i, para in enumerate(last_paragraphs, start=len(paragraphs)-15):
    chinese_count, total_count, density = chinese_char_density(para)
    is_noise = is_likely_noise(para)
    is_content = (density >= min_density and total_count >= min_block_size and not is_noise)
    
    status = "CONTENT" if is_content else ("NOISE" if is_noise else "SHORT")
    print(f"[{i:3d}] {status:8s} | 密度:{density:.2f} | 长度:{total_count:3d} | '{para}'")
