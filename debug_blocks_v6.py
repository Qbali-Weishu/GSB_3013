#!/usr/bin/env python3
"""
调试脚本：检查 BlockExtractor 提取了哪些块
"""

import sys
import os
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from html_cleaner import extract_content_blocks_with_parser, calculate_overall_stats, adaptive_threshold


def debug_sample(file_path: str):
    """
    调试单个样本
    """
    print(f"\n{'='*80}")
    print(f"调试文件: {os.path.basename(file_path)}")
    print(f"{'='*80}")
    
    # 读取文件
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        html_content = f.read()
    
    # 提取内容块
    blocks = extract_content_blocks_with_parser(html_content)
    
    print(f"\n提取到 {len(blocks)} 个内容块\n")
    
    if not blocks:
        print("没有提取到任何内容块！")
        return
    
    # 计算统计信息
    stats = calculate_overall_stats(blocks)
    threshold = adaptive_threshold(stats)
    
    print(f"全文统计:")
    print(f"  中文字符数: {stats['total_chinese']}")
    print(f"  总字符数: {stats['total_chars']}")
    print(f"  全文密度: {stats['overall_density']:.2%}")
    print(f"  密度中位数: {stats['median_density']:.2%}")
    print(f"  密度均值: {stats['mean_density']:.2%}")
    print(f"  密度标准差: {stats['std_density']:.4f}")
    print(f"  自适应阈值: {threshold:.2%}")
    print()
    
    # 显示所有块
    print(f"所有内容块详情 (前20个):")
    print("-" * 80)
    print(f"{'索引':<6} {'标签':<10} {'密度':<10} {'长度':<10} {'是否列表/表格':<15} {'内容预览'}")
    print("-" * 80)
    
    for i, block in enumerate(blocks[:20]):
        preview = block.plain_text[:50].replace('\n', ' ')
        is_list_table = f"{'L' if block.is_list else ''}{'T' if block.is_table else ''}"
        density_status = "✓" if block.density >= threshold else "✗"
        print(f"{i:<6} {block.tag_name:<10} {block.density:<10.2%} {block.total_count:<10} {is_list_table:<15} {density_status} {preview}")
    
    print()
    
    # 显示高密度块
    print(f"高密度块 (密度 >= {threshold:.2%}):")
    print("-" * 80)
    
    high_density_blocks = [(i, b) for i, b in enumerate(blocks) if b.density >= threshold]
    
    if high_density_blocks:
        for i, block in high_density_blocks[:15]:
            preview = block.plain_text[:60].replace('\n', ' ')
            print(f"[{i}] <{block.tag_name}> (密度:{block.density:.2%}, 长度:{block.total_count}): {preview}")
    else:
        print("没有高密度块！")
    
    print()
    
    # 检查是否有连续的高密度块
    if high_density_blocks:
        indices = [i for i, _ in high_density_blocks]
        indices.sort()
        
        print(f"高密度块索引: {indices}")
        print()
        
        # 找最长的连续序列
        max_length = 0
        current_length = 1
        best_start = 0
        best_end = 0
        current_start = 0
        
        for i in range(1, len(indices)):
            if indices[i] == indices[i-1] + 1:
                current_length += 1
            else:
                if current_length > max_length:
                    max_length = current_length
                    best_start = indices[current_start]
                    best_end = indices[i-1]
                current_length = 1
                current_start = i
        
        # 检查最后一个序列
        if current_length > max_length:
            max_length = current_length
            best_start = indices[current_start]
            best_end = indices[-1]
        
        print(f"最长连续高密度块序列: 从 {best_start} 到 {best_end} (长度: {max_length})")
        print()
        
        # 显示这个序列
        print(f"这个序列中的块:")
        for i in range(best_start, best_end + 1):
            if i < len(blocks):
                block = blocks[i]
                preview = block.plain_text[:50].replace('\n', ' ')
                print(f"  [{i}] <{block.tag_name}> (密度:{block.density:.2%}): {preview}")


if __name__ == '__main__':
    test_dir = Path('/Volumes/Data/PROJECT/GSB/26_4_22/3013/test_samples')
    
    # 调试几个关键样本
    test_files = [
        'ecommerce_01_product_detail.html',
        'forum_01_hackintosh.html',
        'qa_02_baiduzhidao_question.html',
        'news_02_apec_summit.html',
    ]
    
    for filename in test_files:
        file_path = test_dir / filename
        if file_path.exists():
            debug_sample(str(file_path))
