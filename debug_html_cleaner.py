#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
直接使用 html_cleaner.py 的函数来调试
"""

import sys
sys.path.insert(0, '/Volumes/Data/PROJECT/GSB/26_4_22/3013')

from html_cleaner import (
    remove_noise_regions,
    extract_content_blocks,
    calculate_overall_stats,
    adaptive_threshold,
    calculate_content_score,
    sliding_window_density
)
import re


def main():
    file_path = '/Volumes/Data/PROJECT/GSB/26_4_22/3013/test_samples/test_08_mixed_noise.html'
    
    with open(file_path, 'r', encoding='utf-8') as f:
        html_content = f.read()
    
    print("=" * 100)
    print("【步骤1：移除噪声区域】")
    print("=" * 100)
    html_cleaned = remove_noise_regions(html_content)
    
    print("\n【步骤2：提取内容块】")
    print("=" * 100)
    blocks = extract_content_blocks(html_cleaned)
    print(f"共提取 {len(blocks)} 个内容块\n")
    
    for i, b in enumerate(blocks):
        score = calculate_content_score(b)
        print(f"[{i:2d}] 标签={b.tag_name:5s} | 密度={b.density:.2f} | 得分={score:6.2f} | 长度={b.total_count:4d}")
        print(f"     内容: {b.text[:80]}...")
        print()
    
    print("\n【步骤3：计算统计信息】")
    print("=" * 100)
    stats = calculate_overall_stats(blocks)
    print(f"总体密度: {stats['overall_density']:.2f}")
    print(f"中位数密度: {stats['median_density']:.2f}")
    print(f"平均密度: {stats['mean_density']:.2f}")
    
    threshold = adaptive_threshold(stats, 0.15)
    print(f"\n自适应阈值: {threshold:.2f}")
    
    print("\n【步骤4：滑动窗口分析】")
    print("=" * 100)
    regions = sliding_window_density(blocks, 3, threshold)
    print(f"找到 {len(regions)} 个高密区域")
    for start, end, avg_score in regions:
        print(f"  区域: [{start}-{end}] 平均得分={avg_score:.2f}")
        for i in range(start, end + 1):
            score = calculate_content_score(blocks[i])
            print(f"    [{i}]: {blocks[i].text[:50]}... (得分={score:.2f})")
    
    print("\n【步骤5：高得分块分析】")
    print("=" * 100)
    all_scores = []
    for i, b in enumerate(blocks):
        score = calculate_content_score(b)
        all_scores.append((i, score, b))
    all_scores.sort(key=lambda x: x[1], reverse=True)
    max_score = all_scores[0][1] if all_scores else 0
    
    high_score_threshold = max_score * 0.6
    print(f"最高得分: {max_score:.2f}")
    print(f"高得分阈值 (60%): {high_score_threshold:.2f}")
    
    high_score_indices = [i for i, score, b in all_scores if score >= high_score_threshold]
    high_score_indices.sort()
    print(f"\n高得分块索引: {high_score_indices}")
    
    print("\n【详细分析每个高得分块】")
    for i, score, b in all_scores:
        if score >= high_score_threshold:
            list_pattern_count = len(re.findall(r'[一二三四五六七八九十\d]+[：:]', b.text))
            is_list = list_pattern_count >= 2
            print(f"\n索引 {i} (得分={score:.2f}, 标签={b.tag_name}, 列表模式数={list_pattern_count}):")
            print(f"  完整内容: {b.text}")
            if is_list:
                print(f"  ⚠️  检测为列表形式")


if __name__ == '__main__':
    main()
