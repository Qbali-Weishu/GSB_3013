#!/usr/bin/env python3
import sys
sys.path.insert(0, '/Volumes/Data/PROJECT/GSB/26_4_22/3013')

from html_cleaner import extract_content_blocks, chinese_char_density, calculate_overall_stats, adaptive_threshold

# 读取测试样本
with open('/Volumes/Data/PROJECT/GSB/26_4_22/3013/test_samples/test_07_ad_noise.html', 'r', encoding='utf-8') as f:
    html_content = f.read()

# 提取内容块
blocks = extract_content_blocks(html_content)

print("=" * 100)
print("内容块分析 (test_07_ad_noise.html)")
print("=" * 100)

for i, block in enumerate(blocks):
    preview = block.text[:60].replace('\n', ' ') + "..." if len(block.text) > 60 else block.text.replace('\n', ' ')
    print(f"[{i:2d}] tag={block.tag_name:6s} | 密度={block.density:.2f} | 长度={block.total_count:4d} | 中文数={block.chinese_count:4d} | {preview}")

print("\n" + "=" * 100)
print("全文统计:")
print("=" * 100)

stats = calculate_overall_stats(blocks)
print(f"总中文数: {stats['total_chinese']}")
print(f"总字符数: {stats['total_chars']}")
print(f"平均密度: {stats['overall_density']:.4f}")
print(f"中位数密度: {stats['median_density']:.4f}")
print(f"有效块数: {stats['valid_blocks']}")

threshold = adaptive_threshold(stats, 0.15)
print(f"\n自适应阈值: {threshold:.4f}")

print("\n" + "=" * 100)
print("高于阈值的块:")
print("=" * 100)

for i, block in enumerate(blocks):
    if block.density >= threshold:
        preview = block.text[:60].replace('\n', ' ') + "..." if len(block.text) > 60 else block.text.replace('\n', ' ')
        print(f"[{i:2d}] ★ 密度={block.density:.2f} | 长度={block.total_count:4d} | {preview}")
