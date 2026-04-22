#!/usr/bin/env python3
"""
网页文本清理工具 - 从HTML文件中提取纯净的可读文本

核心算法：
1. 基于块级标签(p/div/article等)的内容块分割
2. 滑动窗口密度算法检测正文区域
3. 自适应密度阈值（基于全文中文比例动态调整）

功能：
- 剥离HTML标签、CSS样式、JavaScript代码
- 合并多余空白行和空格
- 基于连续中文字符密度识别并提取正文区域
"""

import re
import os
import argparse
from pathlib import Path
from dataclasses import dataclass
from typing import List, Tuple, Optional


@dataclass
class ContentBlock:
    """
    内容块数据结构
    基于HTML块级标签分割的内容单元
    """
    tag_name: str           # 原始标签名（p, div, article等）
    text: str               # 清理后的纯文本
    chinese_count: int      # 中文字符数
    total_count: int        # 总字符数
    density: float          # 中文字符密度
    start_pos: int          # 在原始HTML中的起始位置
    block_index: int        # 块的索引序号


def remove_script_style_noscript(html_content: str) -> str:
    """
    移除HTML中的<script>、<style>、<noscript>标签及其内容
    这是内容块分割的前置步骤
    """
    # 移除script标签及其内容
    html_content = re.sub(
        r'<script\b[^<]*(?:(?!<\/script>)<[^<]*)*<\/script>',
        '', html_content, flags=re.IGNORECASE | re.DOTALL
    )
    # 移除style标签及其内容
    html_content = re.sub(
        r'<style\b[^<]*(?:(?!<\/style>)<[^<]*)*<\/style>',
        '', html_content, flags=re.IGNORECASE | re.DOTALL
    )
    # 移除noscript标签及其内容
    html_content = re.sub(
        r'<noscript\b[^<]*(?:(?!<\/noscript>)<[^<]*)*<\/noscript>',
        '', html_content, flags=re.IGNORECASE | re.DOTALL
    )
    # 移除HTML注释
    html_content = re.sub(r'<!--[\s\S]*?-->', '', html_content)
    return html_content


def extract_text_from_tag_inner(tag_content: str) -> str:
    """
    从标签内部提取纯文本
    移除所有内嵌标签、HTML实体、多余空白
    """
    # 移除所有内嵌标签（如<span>, <a>, <strong>, <em>等）
    text = re.sub(r'<[^>]+>', '', tag_content)
    
    # 替换HTML实体
    text = replace_html_entities(text)
    
    # 标准化空白
    text = normalize_block_whitespace(text)
    
    return text


def replace_html_entities(text: str) -> str:
    """
    替换HTML实体字符为普通字符
    """
    # 常见HTML实体映射
    entities = {
        '&nbsp;': ' ',
        '&amp;': '&',
        '&lt;': '<',
        '&gt;': '>',
        '&quot;': '"',
        '&apos;': "'",
        '&copy;': '©',
        '&reg;': '®',
        '&trade;': '™',
        '&mdash;': '—',
        '&ndash;': '–',
        '&hellip;': '…',
        '&ldquo;': '"',
        '&rdquo;': '"',
        '&lsquo;': "'",
        '&rsquo;': "'",
        '&laquo;': '«',
        '&raquo;': '»',
    }
    
    # 替换具名实体
    for entity, char in entities.items():
        text = text.replace(entity, char)
        text = text.replace(entity.upper(), char)
    
    # 替换数字实体 (&#65; 形式)
    text = re.sub(r'&#(\d+);', lambda m: chr(int(m.group(1))), text)
    # 替换十六进制实体 (&#x41; 形式)
    text = re.sub(r'&#[xX]([0-9a-fA-F]+);', lambda m: chr(int(m.group(1), 16)), text)
    
    return text


def normalize_block_whitespace(text: str) -> str:
    """
    标准化单个内容块内的空白字符
    适合块级标签内部的文本处理
    """
    if not text:
        return ''
    
    # 替换各种空白字符为普通空格
    text = re.sub(r'[\t\r\f\v]+', ' ', text)
    # 替换换行符为空格（块内换行不是段落分隔）
    text = re.sub(r'\n+', ' ', text)
    # 合并连续空格
    text = re.sub(r' +', ' ', text)
    # 移除首尾空格
    text = text.strip()
    
    return text


def chinese_char_density(text: str) -> Tuple[int, int, float]:
    """
    计算文本中的中文字符密度
    返回：(中文字符数, 总字符数, 密度)
    """
    if not text:
        return 0, 0, 0.0
    
    # 匹配中文字符的正则表达式
    chinese_pattern = re.compile(r'[\u4e00-\u9fff]')
    chinese_chars = chinese_pattern.findall(text)
    chinese_count = len(chinese_chars)
    total_count = len(text)
    density = chinese_count / total_count if total_count > 0 else 0.0
    
    return chinese_count, total_count, density


def remove_noise_regions(html_content: str) -> str:
    """
    移除噪声区域的标签及其内容
    这些区域通常不包含正文
    """
    # 噪声标签列表
    noise_tags = ['nav', 'header', 'footer', 'aside', 'noscript']
    
    for tag in noise_tags:
        # 匹配并移除整个标签及其内容
        pattern = r'<{0}\b[^>]*>[\s\S]*?</{0}>'.format(re.escape(tag), re.escape(tag))
        html_content = re.sub(pattern, '', html_content, flags=re.IGNORECASE)
    
    return html_content


def extract_content_blocks(html_content: str) -> List[ContentBlock]:
    """
    基于块级标签分割HTML内容为内容块
    
    改进版：
    1. 先移除噪声区域（nav, header, footer, aside）
    2. 优先提取p标签（正文通常在p标签中）
    3. 避免嵌套标签重复提取
    4. 保留原始顺序
    
    返回：ContentBlock列表，按原始顺序排列
    """
    # 先移除script/style/noscript
    html_content = remove_script_style_noscript(html_content)
    
    # 移除噪声区域
    html_content = remove_noise_regions(html_content)
    
    blocks = []
    extracted_positions = set()  # 记录已提取的位置，避免重复
    
    # 优先提取的标签（按优先级排序）
    # p标签优先级最高，因为正文通常在p标签中
    priority_tags = [
        # 段落标签（优先级最高）
        'p', 'blockquote', 'pre',
        # 语义化内容标签
        'article', 'main', 'section',
        # 标题标签
        'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
        # 列表标签
        'ul', 'ol', 'li',
        # 表格标签
        'table', 'tr', 'td', 'th',
        # 最后才提取div（div可能包含其他标签）
        'div'
    ]
    
    block_index = 0
    
    for tag in priority_tags:
        # 匹配标签（忽略大小写）
        pattern = r'<{0}\b[^>]*>([\s\S]*?)</{0}>'.format(re.escape(tag), re.escape(tag))
        pattern = re.compile(pattern, re.IGNORECASE)
        
        for match in pattern.finditer(html_content):
            start_pos = match.start()
            end_pos = match.end()
            
            # 检查这个区域是否已经被提取过（避免重复）
            # 情况1：当前标签被包含在已提取区域内 → 跳过
            # 情况2：当前标签包含已提取区域 → 跳过（更具体的内容已经被提取）
            should_skip = False
            for (extracted_start, extracted_end) in extracted_positions:
                # 情况1：当前标签被包含在已提取区域内
                if start_pos >= extracted_start and end_pos <= extracted_end:
                    should_skip = True
                    break
                # 情况2：当前标签包含已提取区域
                if start_pos < extracted_start and end_pos > extracted_end:
                    should_skip = True
                    break
            
            if should_skip:
                continue
            
            tag_content = match.group(1)
            
            # 提取标签内的纯文本
            text = extract_text_from_tag_inner(tag_content)
            
            # 跳过空内容块
            if not text or len(text.strip()) < 8:
                continue
            
            # 计算中文字符密度
            chinese_count, total_count, density = chinese_char_density(text)
            
            # 为div标签设置特殊处理
            # div通常是容器，其密度可能较低
            # 如果是div且密度很低，可能只是容器，跳过
            if tag.lower() == 'div':
                # 检查是否包含其他标签（如果包含，说明是容器）
                if re.search(r'<[a-zA-Z]', tag_content):
                    # 包含其他标签，可能是容器，跳过
                    continue
                # div的密度阈值更高
                if density < 0.3:
                    continue
            
            # 创建内容块
            block = ContentBlock(
                tag_name=tag.lower(),
                text=text,
                chinese_count=chinese_count,
                total_count=total_count,
                density=density,
                start_pos=start_pos,
                block_index=block_index
            )
            
            blocks.append(block)
            extracted_positions.add((start_pos, end_pos))
            block_index += 1
    
    # 按原始位置排序
    blocks.sort(key=lambda b: b.start_pos)
    
    # 重新分配索引
    for i, block in enumerate(blocks):
        block.block_index = i
    
    return blocks


def calculate_overall_stats(blocks: List[ContentBlock]) -> dict:
    """
    计算全文统计信息，用于自适应阈值
    
    返回：
    - total_chinese: 全文中文字符数
    - total_chars: 全文总字符数
    - overall_density: 全文平均密度
    - density_distribution: 各块密度的统计分布
    - valid_blocks: 有效内容块数量（非空）
    """
    if not blocks:
        return {
            'total_chinese': 0,
            'total_chars': 0,
            'overall_density': 0.0,
            'median_density': 0.0,
            'valid_blocks': 0
        }
    
    total_chinese = sum(b.chinese_count for b in blocks)
    total_chars = sum(b.total_count for b in blocks)
    overall_density = total_chinese / total_chars if total_chars > 0 else 0.0
    
    # 计算密度中位数
    densities = sorted([b.density for b in blocks])
    n = len(densities)
    if n % 2 == 1:
        median_density = densities[n // 2]
    else:
        median_density = (densities[n // 2 - 1] + densities[n // 2]) / 2
    
    return {
        'total_chinese': total_chinese,
        'total_chars': total_chars,
        'overall_density': overall_density,
        'median_density': median_density,
        'valid_blocks': len(blocks)
    }


def adaptive_threshold(stats: dict, base_increment: float = 0.15) -> float:
    """
    计算自适应密度阈值
    
    算法逻辑：
    1. 基准阈值 = 全文平均密度 + 增量
    2. 如果全文密度很低（< 0.2），说明可能是英文网站或噪声很多，降低要求
    3. 如果全文密度很高（> 0.6），说明中文内容多，提高要求
    
    参数：
    - stats: 全文统计信息
    - base_increment: 基准增量（默认0.15）
    
    返回：自适应的密度阈值
    """
    overall_density = stats['overall_density']
    median_density = stats['median_density']
    
    # 使用中位数更稳健
    base_threshold = median_density + base_increment
    
    # 根据全文密度动态调整
    if overall_density < 0.2:
        # 全文中文密度很低，可能是英文网站，降低要求
        adjusted_threshold = max(0.15, base_threshold - 0.1)
    elif overall_density > 0.6:
        # 全文中文密度很高，提高要求以区分正文和导航
        adjusted_threshold = min(0.7, base_threshold + 0.05)
    else:
        # 正常情况
        adjusted_threshold = base_threshold
    
    # 确保阈值在合理范围内
    adjusted_threshold = max(0.1, min(0.9, adjusted_threshold))
    
    return adjusted_threshold


def calculate_content_score(block: ContentBlock) -> float:
    """
    计算内容块的"正文得分"
    
    核心思想：
    1. 正文块通常更长、密度更高
    2. 广告块虽然密度可能高，但通常很短
    3. 使用 sqrt(长度) 作为权重，这样长块会有明显优势
    
    公式：score = density * sqrt(total_count + 1)
    
    示例：
    - 广告块：密度=0.89，长度=9 → score = 0.89 * 3.0 = 2.67
    - 正文块：密度=0.92，长度=106 → score = 0.92 * 10.3 = 9.48
    """
    import math
    return block.density * math.sqrt(block.total_count + 1)


def sliding_window_density(
    blocks: List[ContentBlock],
    window_size: int = 3,
    min_threshold: float = 0.3
) -> List[Tuple[int, int, float]]:
    """
    滑动窗口密度算法（改进版）
    
    核心思想：
    1. 使用"正文得分"而不是单纯的密度
    2. 正文得分 = 密度 * sqrt(长度)
    3. 这样长且密的正文块会有明显优势
    4. 短广告块即使密度高，得分也低
    
    参数：
    - blocks: 内容块列表
    - window_size: 滑动窗口大小（默认3个块）
    - min_threshold: 最小密度阈值
    
    返回：
    - 高密区域列表：[(start_index, end_index, average_score), ...]
      包含起始索引、结束索引、平均得分
    """
    if not blocks:
        return []
    
    n = len(blocks)
    if n < window_size:
        # 如果块数少于窗口大小，直接检查所有块
        avg_score = sum(calculate_content_score(b) for b in blocks) / n
        # 检查平均密度是否达标
        avg_density = sum(b.density for b in blocks) / n
        if avg_density >= min_threshold:
            return [(0, n - 1, avg_score)]
        return []
    
    # 计算所有滑动窗口的平均得分
    window_scores = []
    for i in range(n - window_size + 1):
        window_blocks = blocks[i:i + window_size]
        
        # 计算窗口的平均得分
        avg_score = sum(calculate_content_score(b) for b in window_blocks) / window_size
        
        # 同时检查密度（确保密度也达标）
        total_chars = sum(b.total_count for b in window_blocks)
        if total_chars > 0:
            weighted_density = sum(b.chinese_count for b in window_blocks) / total_chars
        else:
            weighted_density = sum(b.density for b in window_blocks) / window_size
        
        window_scores.append({
            'start': i,
            'end': i + window_size - 1,
            'score': avg_score,
            'density': weighted_density
        })
    
    # 找出密度高于阈值的窗口
    high_density_windows = [w for w in window_scores if w['density'] >= min_threshold]
    
    if not high_density_windows:
        return []
    
    # 按得分排序（优先选择得分最高的窗口）
    high_density_windows.sort(key=lambda w: w['score'], reverse=True)
    
    # 合并相邻或重叠的高密窗口
    # 首先选择得分最高的窗口作为种子
    if not high_density_windows:
        return []
    
    # 按起始位置排序以便合并
    high_density_windows.sort(key=lambda w: w['start'])
    
    merged_regions = []
    current_region = {
        'start': high_density_windows[0]['start'],
        'end': high_density_windows[0]['end'],
        'total_chinese': sum(b.chinese_count for b in blocks[high_density_windows[0]['start']:high_density_windows[0]['end'] + 1]),
        'total_chars': sum(b.total_count for b in blocks[high_density_windows[0]['start']:high_density_windows[0]['end'] + 1]),
        'total_score': sum(calculate_content_score(b) for b in blocks[high_density_windows[0]['start']:high_density_windows[0]['end'] + 1])
    }
    
    for w in high_density_windows[1:]:
        # 如果当前窗口与合并区域相邻或重叠，扩展合并区域
        if w['start'] <= current_region['end'] + 2:
            current_region['end'] = max(current_region['end'], w['end'])
            current_region['total_chinese'] = sum(b.chinese_count for b in blocks[current_region['start']:current_region['end'] + 1])
            current_region['total_chars'] = sum(b.total_count for b in blocks[current_region['start']:current_region['end'] + 1])
            current_region['total_score'] = sum(calculate_content_score(b) for b in blocks[current_region['start']:current_region['end'] + 1])
        else:
            # 否则，保存当前区域并开始新区域
            avg_score = current_region['total_score'] / (current_region['end'] - current_region['start'] + 1)
            merged_regions.append((current_region['start'], current_region['end'], avg_score))
            current_region = {
                'start': w['start'],
                'end': w['end'],
                'total_chinese': sum(b.chinese_count for b in blocks[w['start']:w['end'] + 1]),
                'total_chars': sum(b.total_count for b in blocks[w['start']:w['end'] + 1])
            }
    
    # 添加最后一个区域
    avg_density = current_region['total_chinese'] / current_region['total_chars'] if current_region['total_chars'] > 0 else 0
    merged_regions.append((current_region['start'], current_region['end'], avg_density))
    
    # 按密度排序（优先选择密度最高的区域）
    merged_regions.sort(key=lambda r: r[2], reverse=True)
    
    return merged_regions


def expand_region(
    blocks: List[ContentBlock],
    start: int,
    end: int,
    threshold: float
) -> Tuple[int, int]:
    """
    尝试向两边扩展高密区域
    检查相邻的块是否也应该被包含（密度接近阈值）
    """
    n = len(blocks)
    
    # 向左扩展
    while start > 0:
        prev_block = blocks[start - 1]
        # 如果前一个块的密度 >= 阈值的80%，且不是空块
        if prev_block.density >= threshold * 0.8 and prev_block.total_count > 10:
            start -= 1
        else:
            break
    
    # 向右扩展
    while end < n - 1:
        next_block = blocks[end + 1]
        if next_block.density >= threshold * 0.8 and next_block.total_count > 10:
            end += 1
        else:
            break
    
    return start, end


def extract_main_content_from_blocks(
    blocks: List[ContentBlock],
    window_size: int = 3,
    base_increment: float = 0.15
) -> str:
    """
    从内容块中提取正文区域（改进版 v4）
    
    核心策略：
    1. 找到所有高得分块（得分 >= 最高得分的60%）
    2. 将高得分块分组为"簇"（彼此距离 <= 5个块的组）
    3. 选择所有"有效簇"（大小 >= 2 的簇，或者如果没有则选择最大的簇）
    4. 合并所有有效簇的内容（按原始顺序）
    5. 额外过滤：排除列表形式的内容、广告形式的内容
    
    参数：
    - blocks: 内容块列表
    - window_size: 滑动窗口大小（备用）
    - base_increment: 自适应阈值的基准增量
    
    返回：提取的正文文本（段落之间用空行分隔）
    """
    if not blocks:
        return ''
    
    # 1. 计算全文统计
    stats = calculate_overall_stats(blocks)
    
    # 2. 计算自适应阈值
    threshold = adaptive_threshold(stats, base_increment)
    
    # 3. 计算所有块的得分和密度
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
    
    if not block_info:
        return ''
    
    # 4. 找到最高得分
    max_score = max(info['score'] for info in block_info)
    
    # 5. 找到所有高得分块（得分 >= 最高得分的60%，且密度达标）
    high_score_threshold = max_score * 0.6
    high_score_indices = [
        info['index'] for info in block_info
        if (info['score'] >= high_score_threshold and 
            info['density'] >= threshold * 0.7 and
            info['length'] >= 10)  # 至少10个字符
    ]
    
    if not high_score_indices:
        # 没有高得分块，回退到得分最高的几个块
        sorted_blocks = sorted(blocks, key=lambda b: calculate_content_score(b), reverse=True)
        top_blocks = sorted_blocks[:3]
        top_blocks.sort(key=lambda b: b.block_index)
        return '\n\n'.join(b.text for b in top_blocks)
    
    # 6. 将高得分块分组为"簇"
    # 簇定义：彼此之间距离 <= 5个块的高得分块组
    high_score_indices.sort()
    clusters = []
    current_cluster = [high_score_indices[0]]
    
    for idx in high_score_indices[1:]:
        if idx - current_cluster[-1] <= 5:
            # 距离上一个簇成员 <= 5，加入当前簇
            current_cluster.append(idx)
        else:
            # 距离太远，开始新簇
            clusters.append(current_cluster)
            current_cluster = [idx]
    
    clusters.append(current_cluster)
    
    # 7. 选择所有"有效簇"
    # 有效簇定义：大小 >= 2 的簇
    # 如果没有大小 >= 2 的簇，选择最大的那个簇
    valid_clusters = []
    
    # 首先尝试选择大小 >= 2 的簇
    for cluster in clusters:
        if len(cluster) >= 2:
            valid_clusters.append(cluster)
    
    # 如果没有，选择最大的簇
    if not valid_clusters:
        clusters.sort(key=lambda c: len(c), reverse=True)
        valid_clusters = [clusters[0]]
    
    # 8. 为每个有效簇收集块，然后按原始顺序合并
    all_selected_blocks = []
    
    for cluster in valid_clusters:
        cluster_start = cluster[0]
        cluster_end = cluster[-1]
        
        # 收集簇范围内的所有块，同时过滤掉噪声
        cluster_blocks = []
        
        for i in range(cluster_start, cluster_end + 1):
            info = block_info[i]
            block = info['block']
            
            # 检查是否应该包含这个块
            # 条件1：是高得分块（得分 >= 最高得分的60%）
            is_high_score = info['score'] >= high_score_threshold
            
            # 条件2：得分 >= 最高得分的50%，且密度达标（可能是正文的一部分）
            is_good_enough = (info['score'] >= max_score * 0.5 and 
                              info['density'] >= threshold * 0.8)
            
            # 额外过滤：排除列表形式的内容
            text = block.text
            list_pattern_count = len(re.findall(r'[一二三四五六七八九十\d]+[：:]', text))
            is_list_content = list_pattern_count >= 2
            
            # 额外过滤：检查是否是广告形式的内容
            is_ad_like = False
            if info['length'] < 100:
                # 检查是否包含价格模式
                price_pattern = r'(\d{2,}元|[￥$]\d{2,}|原价|现价|优惠|抢购|立即购买|限时|限量)'
                if re.search(price_pattern, text):
                    is_ad_like = True
            
            # 如果是高得分块且不是列表/广告内容，包含
            if is_high_score and not is_list_content and not is_ad_like:
                cluster_blocks.append(block)
            # 如果是足够好的块且不是列表/广告内容，也包含
            elif is_good_enough and not is_list_content and not is_ad_like:
                # 额外检查：如果这个块在高得分块之间，更可能是正文
                has_nearby_high_score = False
                for high_idx in cluster:
                    if abs(i - high_idx) <= 2:
                        has_nearby_high_score = True
                        break
                
                # 额外检查：这个块的密度是否与周围高得分块的密度相近
                density_ok = True
                if has_nearby_high_score:
                    # 找到最近的高得分块
                    nearest_high_idx = min(cluster, key=lambda x: abs(i - x))
                    nearest_high_info = block_info[nearest_high_idx]
                    # 如果当前块密度比最近的高得分块低30%以上，可能是广告
                    if info['density'] < nearest_high_info['density'] * 0.7:
                        density_ok = False
                
                if has_nearby_high_score and density_ok:
                    cluster_blocks.append(block)
        
        # 如果这个簇选中的块不够，尝试降低条件
        if len(cluster_blocks) < 2:
            for i in range(cluster_start, cluster_end + 1):
                info = block_info[i]
                block = info['block']
                
                if block in cluster_blocks:
                    continue
                
                # 更宽松的条件
                if (info['score'] >= max_score * 0.3 and 
                    info['density'] >= threshold * 0.5 and
                    info['length'] >= 20):
                    text = block.text
                    list_pattern_count = len(re.findall(r'[一二三四五六七八九十\d]+[：:]', text))
                    if list_pattern_count < 2:
                        cluster_blocks.append(block)
        
        # 添加到总选中列表
        all_selected_blocks.extend(cluster_blocks)
    
    # 9. 按原始顺序排序并去重
    # 去重：同一个块可能被多个簇包含
    seen = set()
    unique_blocks = []
    for block in all_selected_blocks:
        if block.start_pos not in seen:
            seen.add(block.start_pos)
            unique_blocks.append(block)
    
    # 按原始位置排序
    unique_blocks.sort(key=lambda b: b.start_pos)
    
    # 10. 如果选中的块不够，回退到滑动窗口方法
    if len(unique_blocks) < 2:
        regions = sliding_window_density(blocks, window_size, threshold)
        
        if not regions:
            lower_threshold = max(0.15, threshold - 0.15)
            regions = sliding_window_density(blocks, window_size, lower_threshold)
        
        if regions:
            regions.sort(key=lambda r: r[2], reverse=True)
            best_start, best_end, _ = regions[0]
            content_blocks = [blocks[i] for i in range(best_start, best_end + 1) if blocks[i].text]
            if content_blocks:
                return '\n\n'.join(b.text for b in content_blocks)
        
        # 最后回退：返回得分最高的几个块
        sorted_blocks = sorted(blocks, key=lambda b: calculate_content_score(b), reverse=True)
        top_blocks = sorted_blocks[:3]
        top_blocks.sort(key=lambda b: b.block_index)
        return '\n\n'.join(b.text for b in top_blocks)
    
    # 11. 合并文本
    return '\n\n'.join(b.text for b in unique_blocks)


def clean_html(
    html_content: str,
    extract_content: bool = True,
    window_size: int = 3,
    base_increment: float = 0.15
) -> str:
    """
    完整的HTML清理流程
    
    参数：
    - html_content: 原始HTML内容
    - extract_content: 是否提取正文区域（True=提取正文，False=只清理标签）
    - window_size: 滑动窗口大小（默认3）
    - base_increment: 自适应阈值的基准增量（默认0.15）
    
    返回：
    - 清理后的纯文本
    """
    if extract_content:
        # 1. 基于块级标签分割内容块
        blocks = extract_content_blocks(html_content)
        
        if not blocks:
            # 没有找到任何块级标签，回退到简单清理
            return simple_clean(html_content)
        
        # 2. 提取正文区域
        main_content = extract_main_content_from_blocks(
            blocks, window_size, base_increment
        )
        
        return main_content
    else:
        # 不提取正文，只做简单清理
        return simple_clean(html_content)


def simple_clean(html_content: str) -> str:
    """
    简单清理模式：只移除标签、样式、脚本，不提取正文
    """
    # 移除script/style/noscript
    html_content = remove_script_style_noscript(html_content)
    
    # 移除所有HTML标签
    html_content = re.sub(r'<[^>]+>', '', html_content)
    
    # 替换HTML实体
    html_content = replace_html_entities(html_content)
    
    # 标准化空白
    # 替换各种空白字符
    html_content = re.sub(r'[\t\r\f\v]+', ' ', html_content)
    # 合并连续空格
    html_content = re.sub(r' +', ' ', html_content)
    # 处理换行
    html_content = re.sub(r'\n\s*\n', '\n\n', html_content)
    html_content = re.sub(r'\n{3,}', '\n\n', html_content)
    html_content = html_content.strip()
    
    return html_content


def process_file(
    file_path: str,
    output_path: str = None,
    extract_content: bool = True,
    window_size: int = 3,
    base_increment: float = 0.15
) -> str:
    """
    处理单个文件
    
    参数：
    - file_path: 输入文件路径
    - output_path: 输出文件路径（可选）
    - extract_content: 是否提取正文
    - window_size: 滑动窗口大小
    - base_increment: 自适应阈值增量
    
    返回：
    - 清理后的文本内容
    """
    # 读取文件
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        html_content = f.read()
    
    # 清理文本
    clean_text = clean_html(
        html_content,
        extract_content=extract_content,
        window_size=window_size,
        base_increment=base_increment
    )
    
    # 输出到文件或返回
    if output_path:
        # 确保输出目录存在
        output_dir = os.path.dirname(output_path)
        if output_dir and not os.path.exists(output_dir):
            os.makedirs(output_dir, exist_ok=True)
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(clean_text)
        print(f"处理完成: {file_path} -> {output_path}")
    
    return clean_text


def process_directory(
    input_dir: str,
    output_dir: str = None,
    extract_content: bool = True,
    window_size: int = 3,
    base_increment: float = 0.15,
    extensions: list = None
) -> int:
    """
    处理整个目录
    
    参数：
    - input_dir: 输入目录
    - output_dir: 输出目录（可选）
    - extract_content: 是否提取正文
    - window_size: 滑动窗口大小
    - base_increment: 自适应阈值增量
    - extensions: 要处理的文件扩展名列表
    
    返回：
    - 处理的文件数
    """
    if extensions is None:
        extensions = ['.html', '.htm', '.txt']
    
    processed_count = 0
    
    # 遍历目录
    for root, dirs, files in os.walk(input_dir):
        for filename in files:
            file_path = os.path.join(root, filename)
            file_ext = os.path.splitext(filename)[1].lower()
            
            if file_ext in extensions:
                # 计算输出路径
                if output_dir:
                    # 保持相对目录结构
                    rel_path = os.path.relpath(root, input_dir)
                    if rel_path == '.':
                        rel_path = ''
                    output_file_dir = os.path.join(output_dir, rel_path)
                    output_filename = os.path.splitext(filename)[0] + '_clean.txt'
                    output_path = os.path.join(output_file_dir, output_filename)
                else:
                    output_path = None
                
                # 处理文件
                process_file(
                    file_path,
                    output_path=output_path,
                    extract_content=extract_content,
                    window_size=window_size,
                    base_increment=base_increment
                )
                processed_count += 1
    
    return processed_count


def main():
    """
    主函数：命令行接口
    """
    parser = argparse.ArgumentParser(
        description='网页文本清理工具 - 基于滑动窗口密度算法提取正文',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
核心算法：
  1. 基于块级标签(p/div/article等)分割内容块
  2. 滑动窗口计算连续块的平均密度
  3. 自适应阈值（基于全文中文比例动态调整）

示例用法:
  # 处理单个文件
  python html_cleaner.py -i input.html -o output.txt
  
  # 处理整个目录
  python html_cleaner.py -i ./input_dir -o ./output_dir
  
  # 不提取正文，只清理标签
  python html_cleaner.py -i input.html --no-extract
  
  # 调整滑动窗口大小
  python html_cleaner.py -i input.html --window-size 5
  
  # 调整密度阈值增量
  python html_cleaner.py -i input.html --increment 0.2
        '''
    )
    
    parser.add_argument('-i', '--input', required=True,
                        help='输入文件或目录路径')
    parser.add_argument('-o', '--output',
                        help='输出文件或目录路径（可选）')
    parser.add_argument('--no-extract', action='store_true',
                        help='不提取正文区域，只清理HTML标签')
    parser.add_argument('-w', '--window-size', type=int, default=3,
                        help='滑动窗口大小（默认: 3）')
    parser.add_argument('--increment', type=float, default=0.15, dest='base_increment',
                        help='自适应阈值的基准增量（默认: 0.15）')
    parser.add_argument('-e', '--extensions', nargs='+', default=['.html', '.htm', '.txt'],
                        help='要处理的文件扩展名列表 (默认: .html .htm .txt)')
    
    args = parser.parse_args()
    
    # 验证输入路径
    input_path = Path(args.input)
    if not input_path.exists():
        print(f"错误: 输入路径不存在: {args.input}")
        return 1
    
    # 确定是否提取正文
    extract_content = not args.no_extract
    
    # 处理文件或目录
    if input_path.is_file():
        # 处理单个文件
        process_file(
            args.input,
            output_path=args.output,
            extract_content=extract_content,
            window_size=args.window_size,
            base_increment=args.base_increment
        )
        return 0
    elif input_path.is_dir():
        # 处理目录
        count = process_directory(
            args.input,
            output_dir=args.output,
            extract_content=extract_content,
            window_size=args.window_size,
            base_increment=args.base_increment,
            extensions=args.extensions
        )
        print(f"共处理 {count} 个文件")
        return 0
    else:
        print(f"错误: 输入路径类型不支持: {args.input}")
        return 1


if __name__ == '__main__':
    exit(main())
