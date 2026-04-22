#!/usr/bin/env python3
"""
详细调试 _remove_script_style_noscript 和 BlockExtractor
"""

import sys
import os
import re
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def debug_remove_script_style(file_path: str):
    """
    调试 _remove_script_style_noscript 函数
    """
    print(f"\n{'='*80}")
    print(f"调试文件: {os.path.basename(file_path)}")
    print(f"{'='*80}")
    
    # 读取原始文件
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        original = f.read()
    
    print(f"\n--- 原始HTML长度: {len(original)} 字符 ---")
    
    # 计算原始标签数量
    start_tags_orig = re.findall(r'<(\w+)[^>]*>', original)
    end_tags_orig = re.findall(r'</(\w+)>', original)
    print(f"原始开始标签数量: {len(start_tags_orig)}")
    print(f"原始结束标签数量: {len(end_tags_orig)}")
    
    # 使用 html_cleaner 中的 _remove_script_style_noscript
    from html_cleaner import _remove_script_style_noscript
    
    processed = _remove_script_style_noscript(original)
    
    print(f"\n--- 处理后HTML长度: {len(processed)} 字符 ---")
    
    # 计算处理后标签数量
    start_tags_proc = re.findall(r'<(\w+)[^>]*>', processed)
    end_tags_proc = re.findall(r'</(\w+)>', processed)
    print(f"处理后开始标签数量: {len(start_tags_proc)}")
    print(f"处理后结束标签数量: {len(end_tags_proc)}")
    
    # 检查是否有差异
    if len(start_tags_orig) != len(start_tags_proc) + 1:  # +1 是因为移除了 style/script 等
        print(f"\n--- 标签数量差异 ---")
        print(f"原始标签: {start_tags_orig[:30]}")
        print(f"处理后标签: {start_tags_proc[:30]}")
    
    # 检查处理后的HTML是否完整
    if len(processed) < 100:
        print(f"\n--- 处理后的HTML太短，显示全部 ---")
        print(processed)
    else:
        # 显示前500和后500字符
        print(f"\n--- 处理后的HTML前500字符 ---")
        print(processed[:500])
        print(f"\n--- 处理后的HTML后500字符 ---")
        print(processed[-500:])
    
    # 检查是否有未闭合的标签
    if len(start_tags_proc) != len(end_tags_proc):
        print(f"\n--- 警告: 标签不匹配 ---")
        print(f"开始标签: {len(start_tags_proc)}, 结束标签: {len(end_tags_proc)}")
        
        # 统计每个标签的数量
        from collections import Counter
        start_count = Counter(start_tags_proc)
        end_count = Counter(end_tags_proc)
        
        print(f"\n标签统计:")
        all_tags = set(start_count.keys()) | set(end_count.keys())
        for tag in sorted(all_tags):
            s = start_count.get(tag, 0)
            e = end_count.get(tag, 0)
            if s != e:
                print(f"  <{tag}>: 开始={s}, 结束={e} (差异: {s-e})")
    
    return processed


def debug_block_extractor(html_content: str, filename: str):
    """
    调试 BlockExtractor
    """
    print(f"\n{'='*80}")
    print(f"BlockExtractor 调试: {filename}")
    print(f"{'='*80}")
    
    from html.parser import HTMLParser
    
    class SimpleDebugExtractor(HTMLParser):
        def __init__(self):
            super().__init__()
            self.events = []
            self.max_events = 100
            
        def handle_starttag(self, tag, attrs):
            if len(self.events) < self.max_events:
                attrs_dict = dict(attrs)
                class_attr = attrs_dict.get('class', '')[:20]
                self.events.append(f"START: <{tag}> class={class_attr}")
            
        def handle_endtag(self, tag):
            if len(self.events) < self.max_events:
                self.events.append(f"END: </{tag}>")
            
        def handle_data(self, data):
            if len(self.events) < self.max_events and data.strip():
                preview = data.strip()[:30]
                self.events.append(f"DATA: {preview}")
        
        def error(self, message):
            self.events.append(f"ERROR: {message}")
    
    extractor = SimpleDebugExtractor()
    try:
        extractor.feed(html_content)
        extractor.close()
    except Exception as e:
        print(f"解析错误: {e}")
        import traceback
        traceback.print_exc()
    
    print(f"\n--- 解析事件 (前{len(extractor.events)}个) ---")
    for i, event in enumerate(extractor.events):
        print(f"  {i:3d}: {event}")
    
    # 检查是否有解析错误
    if extractor.events and 'ERROR' in extractor.events[-1]:
        print(f"\n--- 解析在错误后停止 ---")


if __name__ == '__main__':
    test_dir = Path('/Volumes/Data/PROJECT/GSB/26_4_22/3013/test_samples')
    
    test_files = [
        'news_02_apec_summit.html',
        'test_06_navigation_noise.html',
    ]
    
    for filename in test_files:
        file_path = test_dir / filename
        if file_path.exists():
            processed = debug_remove_script_style(str(file_path))
            debug_block_extractor(processed, filename)
