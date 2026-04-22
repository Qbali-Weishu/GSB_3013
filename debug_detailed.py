#!/usr/bin/env python3
"""
详细调试脚本 - 分析内容块提取和得分计算
"""

import os
import sys
import math
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from html_cleaner import (
    extract_content_blocks,
    calculate_overall_stats,
    adaptive_threshold,
    calculate_content_score
)


def debug_sample(file_path: str):
    """
    调试单个样本
    """
    filename = os.path.basename(file_path)
    print("=" * 100)
    print(f"【{filename}】详细调试")
    print("=" * 100)
    
    # 读取文件
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        html_content = f.read()
    
    # 提取内容块
    blocks = extract_content_blocks(html_content)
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
    print(f"  自适应阈值: {threshold:.2%}")
    print()
    
    # 计算所有块的得分
    block_info = []
    for i, b in enumerate(blocks):
        score = calculate_content_score(b)
        block_info.append({
            'index': i,
            'block': b,
            'score': score,
            'density': b.density,
            'length': b.total_count
        })
    
    # 按得分排序
    sorted_by_score = sorted(block_info, key=lambda x: x['score'], reverse=True)
    
    print("按得分排序的内容块:")
    print("-" * 100)
    print(f"{'索引':<6} {'标签':<10} {'得分':<10} {'密度':<10} {'长度':<10} {'内容预览'}")
    print("-" * 100)
    
    for info in sorted_by_score[:15]:  # 只显示前15个
        b = info['block']
        preview = b.text[:50].replace('\n', ' ')
        density_status = "✓" if b.density >= threshold else "✗"
        print(f"{info['index']:<6} {b.tag_name:<10} {info['score']:<10.2f} {b.density:<10.2%} {b.total_count:<10} {density_status} {preview}")
    
    print()
    
    # 分析高得分块
    max_score = sorted_by_score[0]['score']
    high_score_threshold = max_score * 0.6
    
    print(f"最高得分: {max_score:.2f}")
    print(f"高得分阈值 (60%): {high_score_threshold:.2f}")
    print()
    
    high_score_blocks = [info for info in block_info if info['score'] >= high_score_threshold]
    print(f"高得分块数量: {len(high_score_blocks)}")
    
    if high_score_blocks:
        high_score_blocks.sort(key=lambda x: x['index'])
        print(f"高得分块索引: {[b['index'] for b in high_score_blocks]}")
        print()
        
        # 分析簇分组
        indices = [b['index'] for b in high_score_blocks]
        indices.sort()
        
        clusters = []
        current_cluster = [indices[0]]
        
        for idx in indices[1:]:
            if idx - current_cluster[-1] <= 5:
                current_cluster.append(idx)
            else:
                clusters.append(current_cluster)
                current_cluster = [idx]
        
        clusters.append(current_cluster)
        
        print(f"簇分组结果:")
        for i, cluster in enumerate(clusters):
            print(f"  簇 {i+1}: 索引 {cluster} (大小: {len(cluster)})")
        
        clusters.sort(key=lambda c: len(c), reverse=True)
        largest_cluster = clusters[0]
        print(f"\n最大簇: 索引 {largest_cluster} (大小: {len(largest_cluster)})")
        
        # 显示最大簇范围内的所有块
        cluster_start = largest_cluster[0]
        cluster_end = largest_cluster[-1]
        
        print(f"\n最大簇范围 [{cluster_start}, {cluster_end}] 内的所有块:")
        print("-" * 100)
        
        for i in range(cluster_start, cluster_end + 1):
            if i >= len(block_info):
                continue
            info = block_info[i]
            b = info['block']
            preview = b.text[:60].replace('\n', ' ')
            
            # 检查是否是高得分块
            is_high_score = info['score'] >= high_score_threshold
            
            # 检查密度是否达标
            density_ok = b.density >= threshold * 0.8
            
            # 检查得分是否足够好 (>= 最高得分的50%)
            is_good_enough = info['score'] >= max_score * 0.5
            
            status = []
            if is_high_score:
                status.append("HIGH")
            if is_good_enough:
                status.append("GOOD")
            if density_ok:
                status.append("DENSITY_OK")
            
            print(f"{i:<4} {'★' if is_high_score else ' '} 得分:{info['score']:<8.2f} 密度:{b.density:<8.2%} 长度:{b.total_count:<6} |{'|'.join(status):<20}| {preview}")
        
        print()
    
    # 显示原始HTML中的正文段落位置（用于对比）
    print("\n" + "=" * 100)
    print("原始HTML中预期的正文段落（用p标签查找）:")
    print("=" * 100)
    
    import re
    # 查找所有p标签内容
    p_pattern = r'<p\b[^>]*>([^<]*(?:<(?!\/p>)[^<]*)*)<\/p>'
    p_matches = list(re.finditer(p_pattern, html_content, re.IGNORECASE | re.DOTALL))
    
    print(f"找到 {len(p_matches)} 个p标签\n")
    
    for i, match in enumerate(p_matches):
        content = match.group(1)
        # 移除内嵌标签
        content = re.sub(r'<[^>]+>', '', content)
        content = content.strip()
        if len(content) < 20:
            continue
        preview = content[:80].replace('\n', ' ')
        chinese_ratio = len(re.findall(r'[\u4e00-\u9fff]', content)) / len(content) if content else 0
        print(f"p[{i}]: 中文比例:{chinese_ratio:.2%} 长度:{len(content):<5} {preview}")


if __name__ == '__main__':
    test_dir = Path('/Volumes/Data/PROJECT/GSB/26_4_22/3013/test_samples')
    
    # 调试几个关键样本
    test_files = [
        'news_01_tech_breakthrough.html',
        'blog_01_programming_journey.html',
    ]
    
    for filename in test_files:
        file_path = test_dir / filename
        if file_path.exists():
            debug_sample(str(file_path))
            print("\n" + "=" * 100 + "\n")
