#!/usr/bin/env python3
"""
批量测试所有测试样本
验证 html_cleaner.py 的正文提取效果（v5版本）
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from html_cleaner import (
    extract_content_blocks_with_parser,
    extract_main_content_from_blocks,
    calculate_overall_stats,
    adaptive_threshold,
    calculate_content_score,
    clean_html
)


def test_sample(file_path: str, expected_keywords: list = None) -> dict:
    """
    测试单个样本
    
    参数:
        file_path: 测试文件路径
        expected_keywords: 预期正文应该包含的关键词列表
    
    返回:
        测试结果字典
    """
    # 读取文件
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        html_content = f.read()
    
    # 使用新API：直接调用 clean_html
    main_content = clean_html(html_content, extract_content=True)
    
    # 同时提取内容块用于统计
    blocks = extract_content_blocks_with_parser(html_content)
    
    if blocks:
        stats = calculate_overall_stats(blocks)
        threshold = adaptive_threshold(stats)
    else:
        stats = {
            'total_chinese': 0,
            'total_chars': 0,
            'overall_density': 0.0,
            'median_density': 0.0,
            'mean_density': 0.0,
            'std_density': 0.0,
            'valid_blocks': 0,
            'densities': []
        }
        threshold = 0.0
    
    # 检查预期关键词
    keyword_check = {}
    if expected_keywords:
        for keyword in expected_keywords:
            keyword_check[keyword] = keyword in main_content
    
    return {
        'file': file_path,
        'block_count': len(blocks),
        'total_chinese': stats['total_chinese'],
        'total_chars': stats['total_chars'],
        'overall_density': stats['overall_density'],
        'median_density': stats['median_density'],
        'mean_density': stats['mean_density'],
        'std_density': stats['std_density'],
        'threshold': threshold,
        'main_content': main_content,
        'keyword_check': keyword_check,
        'blocks': blocks
    }


def print_test_result(result: dict, show_content: bool = True):
    """
    打印测试结果
    """
    filename = os.path.basename(result['file'])
    
    print("=" * 80)
    print(f"【{filename}】")
    print("=" * 80)
    print(f"  内容块数量: {result['block_count']}")
    print(f"  全文中文字符: {result['total_chinese']}")
    print(f"  全文总字符: {result['total_chars']}")
    print(f"  全文密度: {result['overall_density']:.2%}")
    print(f"  密度中位数: {result['median_density']:.2%}")
    print(f"  密度均值: {result['mean_density']:.2%}")
    print(f"  密度标准差: {result['std_density']:.4f}")
    print(f"  自适应阈值: {result['threshold']:.2%}")
    print()
    
    if result['keyword_check']:
        print("  关键词检查:")
        all_passed = True
        for keyword, found in result['keyword_check'].items():
            status = "✓" if found else "✗"
            if not found:
                all_passed = False
            print(f"    {status} '{keyword}'")
        print(f"  关键词检查结果: {'全部通过' if all_passed else '部分失败'}")
        print()
    
    if show_content and result['main_content']:
        print("  提取的正文:")
        print("-" * 80)
        lines = result['main_content'].split('\n')
        for i, line in enumerate(lines[:20]):  # 只显示前20行
            if line.strip():
                print(f"    {line[:120]}{'...' if len(line) > 120 else ''}")
        if len(lines) > 20:
            print(f"    ... (共 {len(lines)} 行)")
        print("-" * 80)
        print()
    
    return all(result['keyword_check'].values()) if result['keyword_check'] else None


def main():
    """
    主测试函数
    """
    test_dir = Path('/Volumes/Data/PROJECT/GSB/26_4_22/3013/test_samples')
    
    # 定义各类型样本的预期关键词（基于实际HTML内容）
    test_cases = {
        # 基础测试 - 基于实际HTML内容
        'test_01_basic_html.html': ['第一段正文', '第二段正文', '最后一段正文'],
        'test_02_javascript.html': ['正文内容', '脚本都已被移除'],
        'test_03_css_style.html': ['这是正文内容'],
        'test_04_html_entities.html': ['引号', '版权符号'],
        'test_05_whitespace.html': ['第一段落', '第二段落'],
        'test_06_navigation_noise.html': ['真正的文章正文', '第二篇段落'],
        'test_07_ad_noise.html': ['真正的正文内容', '第二篇正文段落'],
        'test_08_mixed_noise.html': ['人工智能技术', '深度学习算法'],
        
        # 新闻类
        'news_01_tech_breakthrough.html': ['人工智能技术', '大语言模型', '推理能力'],
        'news_02_apec_summit.html': ['亚太经合组织', '区域经济一体化', '数字经济'],
        
        # 博客类
        'blog_01_programming_journey.html': ['选择Python', '独立开发者', '开源项目'],
        'blog_02_minimalist_life.html': ['极简主义', '财务上', '精神上'],
        
        # 电商类
        'ecommerce_01_product_detail.html': ['MacBook Pro', 'M3 Pro 芯片', 'Liquid Retina XDR 显示屏'],
        'ecommerce_02_shopping_guide.html': ['双11', '预售时间', '理性消费'],
        
        # 论坛类
        'forum_01_hackintosh.html': ['黑苹果安装', 'OpenCore', 'EFI'],
        'forum_02_zhihu_question.html': ['30岁', '互联网公司', '公务员'],
        
        # 问答类
        'qa_01_juejin_question.html': ['异常处理', '捕获具体的异常', 'with 语句'],
        'qa_02_baiduzhidao_question.html': ['四年级数学', '口算题卡', '错题本']
    }
    
    print("=" * 80)
    print("  HTML清理工具 v5 - 批量测试报告")
    print("=" * 80)
    print()
    
    # 按类型分组测试
    categories = {
        '基础测试': [k for k in test_cases if k.startswith('test_')],
        '新闻类': [k for k in test_cases if k.startswith('news_')],
        '博客类': [k for k in test_cases if k.startswith('blog_')],
        '电商类': [k for k in test_cases if k.startswith('ecommerce_')],
        '论坛类': [k for k in test_cases if k.startswith('forum_')],
        '问答类': [k for k in test_cases if k.startswith('qa_')]
    }
    
    total_tests = 0
    passed_tests = 0
    failed_tests = []
    
    for category, files in categories.items():
        print("\n" + "=" * 80)
        print(f"  【{category}】")
        print("=" * 80)
        
        for filename in files:
            file_path = test_dir / filename
            if not file_path.exists():
                print(f"  警告: 文件不存在 - {filename}")
                continue
            
            expected_keywords = test_cases.get(filename, [])
            result = test_sample(str(file_path), expected_keywords)
            total_tests += 1
            
            all_keywords_passed = print_test_result(result, show_content=True)
            
            if all_keywords_passed is not None:
                if all_keywords_passed:
                    passed_tests += 1
                else:
                    failed_tests.append(filename)
    
    # 总结
    print("\n" + "=" * 80)
    print("  测试总结")
    print("=" * 80)
    print(f"  总测试数: {total_tests}")
    print(f"  通过: {passed_tests}")
    print(f"  失败: {len(failed_tests)}")
    
    if failed_tests:
        print(f"  失败的测试: {', '.join(failed_tests)}")
    
    print("=" * 80)


if __name__ == '__main__':
    main()
