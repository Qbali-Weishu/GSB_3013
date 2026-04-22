#!/usr/bin/env python3
"""
调试 BlockExtractor 的行为
"""

import sys
import os
from pathlib import Path
from html.parser import HTMLParser
import re

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 重新实现一个调试版本的 BlockExtractor
class DebugBlockExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.debug_log = []
        self.tag_stack = []
        
    def handle_starttag(self, tag, attrs):
        tag = tag.lower()
        attrs_dict = dict(attrs)
        class_attr = attrs_dict.get('class', '')
        id_attr = attrs_dict.get('id', '')
        
        self.debug_log.append(f"START: <{tag}> class={class_attr} id={id_attr}")
        self.tag_stack.append(tag)
        
    def handle_endtag(self, tag):
        tag = tag.lower()
        self.debug_log.append(f"END: </{tag}> (stack={self.tag_stack})")
        if self.tag_stack and self.tag_stack[-1] == tag:
            self.tag_stack.pop()
        else:
            self.debug_log.append(f"  WARNING: tag mismatch!")
            
    def handle_data(self, data):
        if data.strip():
            self.debug_log.append(f"DATA: {repr(data[:50])}{'...' if len(data) > 50 else ''}")


def test_extractor(file_path: str):
    """
    测试 BlockExtractor
    """
    print(f"\n{'='*80}")
    print(f"测试文件: {os.path.basename(file_path)}")
    print(f"{'='*80}")
    
    # 读取文件
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        html_content = f.read()
    
    # 先看一下原始HTML的结构（只显示关键部分）
    print("\n--- 原始HTML结构预览 ---")
    # 找到所有开始标签
    start_tags = re.findall(r'<(\w+)[^>]*>', html_content)
    end_tags = re.findall(r'</(\w+)>', html_content)
    print(f"开始标签数量: {len(start_tags)}")
    print(f"结束标签数量: {len(end_tags)}")
    print(f"前20个开始标签: {start_tags[:20]}")
    
    # 使用 html_cleaner 中的实际提取器
    from html_cleaner import extract_content_blocks_with_parser
    
    print("\n--- 使用 html_cleaner 提取 ---")
    blocks = extract_content_blocks_with_parser(html_content)
    print(f"提取到 {len(blocks)} 个内容块")
    
    for i, block in enumerate(blocks[:10]):  # 只显示前10个
        print(f"\n块 {i}:")
        print(f"  标签: {block.tag_name}")
        print(f"  密度: {block.density:.2%}")
        print(f"  长度: {block.total_count}")
        print(f"  文本: {block.text[:80]}{'...' if len(block.text) > 80 else ''}")


if __name__ == '__main__':
    test_dir = Path('/Volumes/Data/PROJECT/GSB/26_4_22/3013/test_samples')
    
    test_files = [
        'news_02_apec_summit.html',
        'ecommerce_01_product_detail.html',
        'test_06_navigation_noise.html',
    ]
    
    for filename in test_files:
        file_path = test_dir / filename
        if file_path.exists():
            test_extractor(str(file_path))
