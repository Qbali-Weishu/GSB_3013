#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
调试 test_08_mixed_noise.html 的内容块提取
"""

import re
import math
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class ContentBlock:
    tag_name: str
    text: str
    chinese_count: int
    total_count: int
    density: float
    start_pos: int
    block_index: int


def count_chinese_characters(text: str) -> int:
    chinese_pattern = re.compile(r'[\u4e00-\u9fff]')
    return len(chinese_pattern.findall(text))


def calculate_content_score(chinese_count: int, total_count: int, density: float) -> float:
    return density * math.sqrt(total_count + 1)


def extract_content_blocks(html_content: str) -> List[ContentBlock]:
    from html.parser import HTMLParser
    
    class BlockExtractor(HTMLParser):
        def __init__(self):
            super().__init__()
            self.blocks = []
            self.tag_stack = []
            self.current_text = []
            self.block_index = 0
            self.extracted_positions = set()
            
            self.priority_tags = [
                'p', 'blockquote', 'pre',
                'article', 'main', 'section',
                'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
                'div', 'li'
            ]
        
        def handle_starttag(self, tag, attrs):
            tag_lower = tag.lower()
            if tag_lower in self.priority_tags:
                self.tag_stack.append({
                    'tag': tag_lower,
                    'start_pos': self.getpos(),
                    'text_start': len(self.current_text)
                })
        
        def handle_data(self, data):
            self.current_text.append(data)
        
        def handle_endtag(self, tag):
            tag_lower = tag.lower()
            if tag_lower in self.priority_tags and self.tag_stack:
                if self.tag_stack[-1]['tag'] == tag_lower:
                    tag_info = self.tag_stack.pop()
                    text_parts = self.current_text[tag_info['text_start']:]
                    text = ''.join(text_parts)
                    text = re.sub(r'\s+', ' ', text).strip()
                    
                    if len(text) >= 5:
                        chinese_count = count_chinese_characters(text)
                        total_count = len(text)
                        density = chinese_count / total_count if total_count > 0 else 0.0
                        
                        start_pos = tag_info['start_pos'][0] if tag_info['start_pos'] else 0
                        
                        is_fully_included = False
                        for (ext_start, ext_end) in self.extracted_positions:
                            if start_pos >= ext_start and start_pos <= ext_end:
                                is_fully_included = True
                                break
                        
                        if is_fully_included:
                            return
                        
                        contains_extracted = False
                        for (ext_start, ext_end) in self.extracted_positions:
                            if start_pos < ext_start:
                                contains_extracted = True
                                break
                        
                        if contains_extracted:
                            print(f"    ⚠️  跳过包含已提取区域的 {tag_lower}: '{text[:30]}...'")
                            return
                        
                        block = ContentBlock(
                            tag_name=tag_lower,
                            text=text,
                            chinese_count=chinese_count,
                            total_count=total_count,
                            density=density,
                            start_pos=start_pos,
                            block_index=self.block_index
                        )
                        
                        self.blocks.append(block)
                        self.extracted_positions.add((start_pos, start_pos + len(text)))
                        self.block_index += 1
        
        def get_blocks(self):
            return self.blocks
    
    extractor = BlockExtractor()
    extractor.feed(html_content)
    extractor.close()
    
    return extractor.get_blocks()


def main():
    file_path = '/Volumes/Data/PROJECT/GSB/26_4_22/3013/test_samples/test_08_mixed_noise.html'
    
    with open(file_path, 'r', encoding='utf-8') as f:
        html_content = f.read()
    
    blocks = extract_content_blocks(html_content)
    
    print(f"共提取 {len(blocks)} 个内容块\n")
    print("=" * 100)
    
    all_scores = []
    for i, b in enumerate(blocks):
        score = calculate_content_score(b.chinese_count, b.total_count, b.density)
        all_scores.append((i, score, b))
    
    all_scores.sort(key=lambda x: x[1], reverse=True)
    max_score = all_scores[0][1] if all_scores else 0
    
    print("\n【按得分排序的内容块】")
    print("-" * 100)
    for rank, (orig_idx, score, b) in enumerate(all_scores, 1):
        is_high_score = score >= max_score * 0.6
        is_list = len(re.findall(r'[一二三四五六七八九十\d]+[：:]', b.text)) >= 2
        marker = "⭐" if is_high_score else "  "
        list_marker = " 📋列表" if is_list else ""
        print(f"{marker} 排名{rank:2d} | 原索引{orig_idx:2d} | 得分={score:6.2f} | 密度={b.density:.2f} | 长度={b.total_count:4d} | 标签={b.tag_name:5s}{list_marker}")
        print(f"     内容: {b.text[:80]}...")
        print()
    
    print("\n【高得分块（得分 >= 最高得分的60%）】")
    print("-" * 100)
    high_score_indices = [orig_idx for orig_idx, score, b in all_scores if score >= max_score * 0.6]
    high_score_indices.sort()
    print(f"高得分块索引: {high_score_indices}")
    
    print("\n【高得分块分组为簇（距离 <= 5）】")
    print("-" * 100)
    if high_score_indices:
        high_score_indices.sort()
        clusters = []
        current_cluster = [high_score_indices[0]]
        
        for idx in high_score_indices[1:]:
            if idx - current_cluster[-1] <= 5:
                current_cluster.append(idx)
            else:
                clusters.append(current_cluster)
                current_cluster = [idx]
        
        clusters.append(current_cluster)
        
        for i, cluster in enumerate(clusters, 1):
            print(f"簇 {i}: 索引 {cluster} (大小={len(cluster)})")
    
    print("\n【详细分析每个高得分块】")
    print("-" * 100)
    for orig_idx, score, b in all_scores:
        if score >= max_score * 0.6:
            is_list = len(re.findall(r'[一二三四五六七八九十\d]+[：:]', b.text)) >= 2
            print(f"\n索引 {orig_idx} (得分={score:.2f}, 标签={b.tag_name}):")
            print(f"  完整内容: {b.text}")
            if is_list:
                print(f"  ⚠️  检测为列表形式的内容")
            else:
                print(f"  ✅ 不是列表形式")


if __name__ == '__main__':
    main()
