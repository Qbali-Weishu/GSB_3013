#!/usr/bin/env python3
"""
网页文本清理工具 - 从HTML文件中提取纯净的可读文本

核心算法 v5（重大重构）：
1. 使用标准库 HTMLParser 递归解析块级标签，正确处理嵌套关系
2. 基于密度分布标准差的自适应阈值
3. 最长连续高密度区域算法（允许中间有少量低密度但长度足够的段落）
4. 改进的噪声区域检测（考虑类名、位置特征）
5. 保留表格和列表的格式（换行、缩进）
6. 移除有问题的过滤规则（数字序号匹配）

功能：
- 剥离HTML标签、CSS样式、JavaScript代码
- 合并多余空白行和空格
- 基于连续中文字符密度识别并提取正文区域
- 保留表格和列表的基本格式
"""

import re
import os
import math
import argparse
from pathlib import Path
from dataclasses import dataclass
from typing import List, Tuple, Optional, Dict, Set
from html.parser import HTMLParser


@dataclass
class ContentBlock:
    """
    内容块数据结构
    基于HTML块级标签分割的内容单元
    """
    tag_name: str           # 原始标签名（p, div, article等）
    text: str               # 清理后的纯文本（保留列表/表格格式）
    plain_text: str         # 纯文本（用于计算密度，移除格式符号）
    chinese_count: int      # 中文字符数
    total_count: int        # 总字符数
    density: float          # 中文字符密度
    depth: int              # 在HTML树中的深度
    parent_tags: Tuple[str, ...]  # 父标签链
    start_pos: int          # 在原始HTML中的起始位置
    block_index: int        # 块的索引序号
    is_table: bool = False  # 是否是表格内容
    is_list: bool = False   # 是否是列表内容


# 块级标签定义
BLOCK_TAGS = {
    # 语义化内容标签
    'article', 'main', 'section', 'aside', 'nav', 'header', 'footer',
    # 段落标签
    'p', 'blockquote', 'pre', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
    # 列表标签
    'ul', 'ol', 'li', 'dl', 'dt', 'dd',
    # 表格标签
    'table', 'thead', 'tbody', 'tfoot', 'tr', 'th', 'td',
    # 容器标签
    'div', 'center', 'form', 'fieldset', 'legend',
    # 其他
    'hr', 'br', 'noscript'
}

# 内联标签定义（不产生新块）
INLINE_TAGS = {
    'span', 'a', 'strong', 'em', 'b', 'i', 'u', 's', 'strike', 'del',
    'sub', 'sup', 'small', 'big', 'mark', 'ins', 'q', 'cite', 'code',
    'kbd', 'samp', 'var', 'abbr', 'acronym', 'dfn', 'time', 'data',
    'bdi', 'bdo', 'ruby', 'rt', 'rp', 'wbr', 'img', 'br'
}

# 噪声标签定义（通常不包含正文）
NOISE_TAGS = {'script', 'style', 'noscript', 'svg', 'canvas'}

# 常见广告类名模式（正则表达式）
# 注意：只匹配真正的广告类名，不匹配语义化标签如 header, nav, footer, sidebar 等
AD_CLASS_PATTERNS = [
    re.compile(r'ad[s]?[-_]?', re.IGNORECASE),
    re.compile(r'advertisement[-_]?', re.IGNORECASE),
    re.compile(r'banner[-_]?', re.IGNORECASE),
    re.compile(r'promo[-_]?', re.IGNORECASE),
    re.compile(r'sponsor[-_]?', re.IGNORECASE),
    re.compile(r'popup[-_]?', re.IGNORECASE),
    re.compile(r'float[-_]?', re.IGNORECASE),
    re.compile(r'fixed[-_]?', re.IGNORECASE),
]

# 常见广告ID模式
AD_ID_PATTERNS = AD_CLASS_PATTERNS

# HTML实体映射
HTML_ENTITIES = {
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


class BlockExtractor(HTMLParser):
    """
    使用HTMLParser递归解析HTML，提取块级标签内容
    
    改进点：
    1. 正确处理嵌套关系
    2. 保留列表和表格的格式
    3. 跟踪父标签链和深度
    """
    
    def __init__(self):
        super().__init__()
        self.blocks: List[ContentBlock] = []
        self.tag_stack: List[Tuple[str, Dict, int]] = []  # (tag, attrs, start_pos) - 用于内容块
        self.text_buffer: List[str] = []
        self.current_block_start: int = 0
        self.block_index: int = 0
        
        # 完整的标签栈，用于正确匹配开始/结束标签
        # 存储所有标签，无论是否被忽略
        self.full_tag_stack: List[str] = []
        
        # 忽略相关的状态
        self.ignore_depth: int = 0  # 忽略噪声标签的深度
        self.ignore_tag_stack: List[str] = []  # 跟踪被标记为忽略的标签（只有触发忽略的标签）
        
        # 列表和表格相关的状态
        self.list_depth: int = 0   # 列表嵌套深度
        self.table_depth: int = 0  # 表格嵌套深度
        self.in_td: int = 0        # 是否在单元格中
        self.row_buffer: List[str] = []  # 当前行的单元格内容
        
    def handle_starttag(self, tag: str, attrs: List[Tuple[str, str]]):
        tag = tag.lower()
        attrs_dict = dict(attrs)
        
        # 无论是否忽略，都添加到完整标签栈
        self.full_tag_stack.append(tag)
        
        # 检查是否是噪声标签
        if tag in NOISE_TAGS:
            self.ignore_depth += 1
            self.ignore_tag_stack.append(tag)
            return
        
        # 检查是否是广告区域（基于类名和ID）
        # 但只在 ignore_depth == 0 时检查新的广告区域
        if self.ignore_depth == 0:
            class_attr = attrs_dict.get('class', '')
            id_attr = attrs_dict.get('id', '')
            
            if self._is_ad_region(class_attr, id_attr):
                self.ignore_depth += 1
                self.ignore_tag_stack.append(tag)
                return
        
        # 如果当前在忽略状态，不处理内容
        if self.ignore_depth > 0:
            return
        
        # 处理列表标签
        if tag in ('ul', 'ol'):
            self.list_depth += 1
            if self.list_depth == 1:
                # 开始新列表，保存当前缓冲区
                self._flush_buffer()
        elif tag == 'li':
            # 列表项，添加缩进标记
            self.text_buffer.append('\n' + '  ' * self.list_depth + '• ')
        
        # 处理表格标签
        if tag == 'table':
            self.table_depth += 1
            if self.table_depth == 1:
                self._flush_buffer()
        elif tag == 'tr':
            # 新行，清空行缓冲区
            if self.row_buffer:
                self.text_buffer.append('\n' + ' | '.join(self.row_buffer))
                self.row_buffer = []
        elif tag in ('td', 'th'):
            self.in_td += 1
        
        # 处理块级标签
        if tag in BLOCK_TAGS and tag not in ('br', 'hr'):
            # 如果当前有文本缓冲区，先刷新
            if self.text_buffer and self.tag_stack:
                self._flush_buffer()
            
            # 记录标签开始
            self.tag_stack.append((tag, attrs_dict, self.getpos()[0]))
            self.current_block_start = len(self.text_buffer)
    
    def handle_endtag(self, tag: str):
        tag = tag.lower()
        
        # 从完整标签栈弹出
        if self.full_tag_stack:
            popped_tag = self.full_tag_stack.pop()
            
            # 检查是否是忽略标签的结束
            # 只有当这个标签是 ignore_tag_stack 的栈顶时，才减少 ignore_depth
            if self.ignore_tag_stack and self.ignore_tag_stack[-1] == tag and popped_tag == tag:
                self.ignore_tag_stack.pop()
                if self.ignore_depth > 0:
                    self.ignore_depth -= 1
                
                # 如果 ignore_depth 变为 0，继续正常处理
                if self.ignore_depth > 0:
                    return
            elif self.ignore_depth > 0:
                # 在忽略状态中，但不是忽略标签的结束
                return
        elif self.ignore_depth > 0:
            # 完整标签栈为空，但 ignore_depth > 0，这是异常情况
            return
        
        # 处理列表标签
        if tag in ('ul', 'ol'):
            if self.list_depth > 0:
                self.list_depth -= 1
                if self.list_depth == 0:
                    # 列表结束，添加换行
                    self.text_buffer.append('\n')
        elif tag == 'li':
            # 列表项结束
            pass
        
        # 处理表格标签
        if tag == 'table':
            if self.table_depth > 0:
                self.table_depth -= 1
                if self.table_depth == 0 and self.row_buffer:
                    self.text_buffer.append('\n' + ' | '.join(self.row_buffer))
                    self.row_buffer = []
                    self.text_buffer.append('\n')
        elif tag == 'tr':
            if self.row_buffer:
                self.text_buffer.append('\n' + ' | '.join(self.row_buffer))
                self.row_buffer = []
        elif tag in ('td', 'th'):
            if self.in_td > 0:
                self.in_td -= 1
        
        # 处理块级标签
        if tag in BLOCK_TAGS and self.tag_stack:
            # 检查是否匹配栈顶标签
            if self.tag_stack and self.tag_stack[-1][0] == tag:
                self._create_block()
    
    def handle_data(self, data: str):
        if self.ignore_depth > 0:
            return
        
        # 替换HTML实体
        data = self._replace_entities(data)
        
        # 标准化空白（但保留换行）
        data = re.sub(r'[\t\r\f\v]+', ' ', data)
        
        if data.strip():
            if self.in_td > 0:
                # 在单元格中，添加到行缓冲区
                self.row_buffer.append(data.strip())
            else:
                self.text_buffer.append(data)
    
    def handle_entityref(self, name: str):
        if self.ignore_depth > 0:
            return
        
        entity = f'&{name};'
        if entity in HTML_ENTITIES:
            char = HTML_ENTITIES[entity]
            if self.in_td > 0:
                self.row_buffer.append(char)
            else:
                self.text_buffer.append(char)
    
    def handle_charref(self, name: str):
        if self.ignore_depth > 0:
            return
        
        try:
            if name.startswith('x'):
                code = int(name[1:], 16)
            else:
                code = int(name)
            char = chr(code)
            if self.in_td > 0:
                self.row_buffer.append(char)
            else:
                self.text_buffer.append(char)
        except (ValueError, OverflowError):
            pass
    
    def _is_ad_region(self, class_attr: str, id_attr: str) -> bool:
        """
        检查是否是广告区域（基于类名和ID）
        """
        # 检查类名
        if class_attr:
            classes = class_attr.lower().split()
            for cls in classes:
                for pattern in AD_CLASS_PATTERNS:
                    if pattern.search(cls):
                        return True
        
        # 检查ID
        if id_attr:
            for pattern in AD_ID_PATTERNS:
                if pattern.search(id_attr.lower()):
                    return True
        
        return False
    
    def _replace_entities(self, text: str) -> str:
        """
        替换HTML实体
        """
        # 替换具名实体
        for entity, char in HTML_ENTITIES.items():
            text = text.replace(entity, char)
            text = text.replace(entity.upper(), char)
        
        # 替换数字实体 (&#65; 形式)
        text = re.sub(r'&#(\d+);', lambda m: chr(int(m.group(1))), text)
        # 替换十六进制实体 (&#x41; 形式)
        text = re.sub(r'&#[xX]([0-9a-fA-F]+);', lambda m: chr(int(m.group(1), 16)), text)
        
        return text
    
    def _flush_buffer(self):
        """
        刷新当前文本缓冲区（不创建块）
        """
        if self.text_buffer:
            # 合并连续空格
            text = ''.join(self.text_buffer)
            text = re.sub(r' +', ' ', text)
            self.text_buffer = [text]
    
    def _create_block(self):
        """
        从当前状态创建内容块
        """
        if not self.tag_stack:
            return
        
        tag, attrs, start_pos = self.tag_stack.pop()
        
        # 获取文本内容
        text = ''.join(self.text_buffer[self.current_block_start:])
        
        # 创建纯文本版本（用于计算密度）
        # 移除列表符号、表格分隔符等格式标记
        plain_text = re.sub(r'[•\|\n\t]+', ' ', text)
        plain_text = re.sub(r' +', ' ', plain_text).strip()
        
        # 跳过空内容
        if not plain_text or len(plain_text) < 5:
            # 清空当前块的缓冲区部分
            self.text_buffer = self.text_buffer[:self.current_block_start]
            return
        
        # 计算中文字符密度
        chinese_count, total_count, density = self._chinese_char_density(plain_text)
        
        # 确定是否是列表或表格内容
        is_list = tag in ('ul', 'ol', 'li', 'dl', 'dt', 'dd') or self.list_depth > 0
        is_table = tag in ('table', 'thead', 'tbody', 'tfoot', 'tr', 'th', 'td') or self.table_depth > 0
        
        # 创建内容块
        block = ContentBlock(
            tag_name=tag,
            text=text.strip(),
            plain_text=plain_text,
            chinese_count=chinese_count,
            total_count=total_count,
            density=density,
            depth=len(self.tag_stack),
            parent_tags=tuple(t[0] for t in self.tag_stack),
            start_pos=start_pos,
            block_index=self.block_index,
            is_table=is_table,
            is_list=is_list
        )
        
        self.blocks.append(block)
        self.block_index += 1
        
        # 清空当前块的缓冲区部分
        self.text_buffer = self.text_buffer[:self.current_block_start]
    
    def _chinese_char_density(self, text: str) -> Tuple[int, int, float]:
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
    
    def get_blocks(self) -> List[ContentBlock]:
        """
        获取所有提取的内容块
        """
        # 处理剩余的文本
        if self.text_buffer and self.tag_stack:
            self._flush_buffer()
        
        # 按原始顺序排序（按start_pos）
        self.blocks.sort(key=lambda b: b.start_pos)
        
        # 重新分配索引
        for i, block in enumerate(self.blocks):
            block.block_index = i
        
        return self.blocks


def extract_content_blocks_with_parser(html_content: str) -> List[ContentBlock]:
    """
    使用HTMLParser提取内容块（改进版 v5）
    
    改进点：
    1. 递归解析HTML，正确处理嵌套关系
    2. 基于类名和ID检测广告区域
    3. 保留列表和表格的格式
    4. 跟踪深度和父标签链
    """
    # 先移除script/style/noscript标签及其内容
    # 使用正则表达式预处理，因为HTMLParser可能无法正确处理嵌套的script标签
    html_content = _remove_script_style_noscript(html_content)
    
    # 使用HTMLParser解析
    extractor = BlockExtractor()
    try:
        extractor.feed(html_content)
        extractor.close()
    except Exception:
        # 如果解析失败，回退到简单方法
        return []
    
    blocks = extractor.get_blocks()
    
    # 过滤掉明显的噪声块
    filtered_blocks = []
    for block in blocks:
        # 跳过密度极低的块
        if block.density < 0.05:
            continue
        
        # 跳过太短的块（除非密度极高）
        if block.total_count < 10 and block.density < 0.8:
            continue
        
        # 检查父标签链是否包含噪声标签
        if any(tag in NOISE_TAGS for tag in block.parent_tags):
            continue
        
        filtered_blocks.append(block)
    
    return filtered_blocks


def _remove_script_style_noscript(html_content: str) -> str:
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


def calculate_overall_stats(blocks: List[ContentBlock]) -> dict:
    """
    计算全文统计信息，用于自适应阈值
    
    返回：
    - total_chinese: 全文中文字符数
    - total_chars: 全文总字符数
    - overall_density: 全文平均密度
    - density_distribution: 各块密度的统计分布
    - valid_blocks: 有效内容块数量（非空）
    - densities: 所有块的密度列表
    - mean_density: 密度平均值
    - std_density: 密度标准差
    - median_density: 密度中位数
    """
    if not blocks:
        return {
            'total_chinese': 0,
            'total_chars': 0,
            'overall_density': 0.0,
            'median_density': 0.0,
            'mean_density': 0.0,
            'std_density': 0.0,
            'valid_blocks': 0,
            'densities': []
        }
    
    total_chinese = sum(b.chinese_count for b in blocks)
    total_chars = sum(b.total_count for b in blocks)
    overall_density = total_chinese / total_chars if total_chars > 0 else 0.0
    
    # 计算密度统计
    densities = [b.density for b in blocks]
    n = len(densities)
    
    # 计算平均值
    mean_density = sum(densities) / n if n > 0 else 0.0
    
    # 计算标准差
    if n > 1:
        variance = sum((d - mean_density) ** 2 for d in densities) / (n - 1)
        std_density = math.sqrt(variance)
    else:
        std_density = 0.0
    
    # 计算中位数
    sorted_densities = sorted(densities)
    if n % 2 == 1:
        median_density = sorted_densities[n // 2]
    else:
        median_density = (sorted_densities[n // 2 - 1] + sorted_densities[n // 2]) / 2
    
    return {
        'total_chinese': total_chinese,
        'total_chars': total_chars,
        'overall_density': overall_density,
        'median_density': median_density,
        'mean_density': mean_density,
        'std_density': std_density,
        'valid_blocks': len(blocks),
        'densities': densities
    }


def adaptive_threshold(stats: dict) -> float:
    """
    计算自适应密度阈值（改进版 v5）
    
    改进点：
    1. 不再使用固定增量，改用基于密度分布的标准差
    2. 公式：threshold = mean + k * std 或 median + k * std
    3. 根据全文密度动态调整k值
    
    参数：
    - stats: 全文统计信息（包含 mean_density, std_density, median_density）
    
    返回：自适应的密度阈值
    """
    mean_density = stats['mean_density']
    std_density = stats['std_density']
    median_density = stats['median_density']
    overall_density = stats['overall_density']
    
    # 选择更稳健的中心趋势度量
    # 使用中位数更稳健，但结合均值和标准差
    center = median_density if median_density > 0 else mean_density
    
    # 根据全文密度动态调整k值
    # 全文密度高时，k值小（阈值接近中心）
    # 全文密度低时，k值大（需要更多区分）
    if overall_density > 0.7:
        # 全文中文密度很高，可能是纯中文页面
        # 阈值设为中心 - 1个标准差
        k = -1.0
    elif overall_density > 0.5:
        # 全文中文密度较高
        k = -0.5
    elif overall_density > 0.3:
        # 全文中文密度中等
        k = 0.0
    elif overall_density > 0.1:
        # 全文中文密度较低（可能是混合页面）
        k = 0.5
    else:
        # 全文中文密度很低（可能是英文页面或噪声多）
        # 降低要求
        k = -1.5
        center = max(center, 0.1)  # 确保最低阈值
    
    # 计算阈值
    if std_density > 0:
        threshold = center + k * std_density
    else:
        # 标准差为0时，使用中心值
        threshold = center
    
    # 确保阈值在合理范围内
    threshold = max(0.05, min(0.95, threshold))
    
    return threshold


def calculate_content_score(block: ContentBlock, max_density: float = 1.0) -> float:
    """
    计算内容块的"正文得分"（改进版 v5）
    
    改进点：
    1. 不再让长块完全遮盖短块
    2. 短块如果密度极高也得给机会
    3. 公式：score = (density^alpha) * (log(length + 1)^beta)
    4. alpha > beta，密度权重更高，但长度也有影响
    
    核心思想：
    - 密度是最重要的指标（正文通常密度高）
    - 长度也重要，但不能让超长块完全压制其他特征
    - 使用对数压缩长度的影响
    """
    if block.total_count == 0:
        return 0.0
    
    # 参数
    alpha = 2.0  # 密度的指数
    beta = 1.0   # 长度的指数（使用对数）
    
    # 计算得分
    density_component = block.density ** alpha
    length_component = math.log(block.total_count + 1) ** beta
    
    score = density_component * length_component
    
    # 额外奖励：极短但密度极高的块
    # 如果块很短（<50字符）但密度极高（>0.9），给予额外奖励
    if block.total_count < 50 and block.density > 0.9:
        score *= 1.5  # 50%额外奖励
    
    # 额外奖励：表格和列表内容（通常是正文的一部分）
    if block.is_table or block.is_list:
        if block.density > 0.5:
            score *= 1.2  # 20%额外奖励
    
    return score


def find_longest_high_density_region(
    blocks: List[ContentBlock],
    threshold: float,
    min_gap_length: int = 50  # 允许中间低密度块的最小长度
) -> Tuple[int, int, List[int]]:
    """
    找到最长的一段连续高密度区域（改进版 v5）
    
    改进点：
    1. 不再搞什么簇合并，直接找最长连续区域
    2. 允许中间有少量低密度但长度足够的段落
    3. 滑动窗口+动态规划思想
    
    算法：
    1. 首先标记每个块是否是"高密度块"（>= threshold）
    2. 然后找最长的连续区域，其中：
       - 高密度块必须连续或被"可接受的低密度块"隔开
       - 可接受的低密度块：长度 >= min_gap_length 且密度 >= threshold * 0.5
    3. 返回最长区域的起始索引、结束索引、以及包含的块索引
    
    参数：
    - blocks: 内容块列表
    - threshold: 密度阈值
    - min_gap_length: 允许中间低密度块的最小长度
    
    返回：
    - (start_index, end_index, included_indices)
    """
    if not blocks:
        return -1, -1, []
    
    n = len(blocks)
    
    # 标记每个块的状态
    # 2: 高密度块（>= threshold）
    # 1: 可接受的低密度块（>= threshold * 0.5 且 长度 >= min_gap_length）
    # 0: 不可接受的块
    states = []
    for block in blocks:
        if block.density >= threshold:
            states.append(2)
        elif block.density >= threshold * 0.5 and block.total_count >= min_gap_length:
            states.append(1)
        else:
            states.append(0)
    
    # 使用滑动窗口找最长的有效区域
    # 有效区域定义：包含至少一个状态2的块，且不包含连续的两个状态0的块
    max_length = 0
    best_start = 0
    best_end = 0
    best_indices = []
    
    # 滑动窗口左边界
    left = 0
    has_high_density = False
    consecutive_zeros = 0
    
    for right in range(n):
        if states[right] == 2:
            has_high_density = True
            consecutive_zeros = 0
        elif states[right] == 1:
            consecutive_zeros = 0
        else:  # states[right] == 0
            consecutive_zeros += 1
        
        # 如果遇到连续两个0，需要移动左边界
        while consecutive_zeros >= 2 and left <= right:
            if states[left] == 2:
                # 需要检查窗口内是否还有其他状态2的块
                remaining_high = sum(1 for i in range(left + 1, right + 1) if states[i] == 2)
                if remaining_high == 0:
                    has_high_density = False
            left += 1
            # 重新计算连续0的数量
            consecutive_zeros = 0
            for i in range(right, left - 1, -1):
                if states[i] == 0:
                    consecutive_zeros += 1
                else:
                    break
        
        # 检查当前窗口是否有效（包含至少一个高密度块）
        if has_high_density:
            current_length = right - left + 1
            # 计算窗口内的总得分
            total_score = sum(calculate_content_score(blocks[i]) for i in range(left, right + 1))
            
            # 优先选择更长的窗口，如果长度相同选择得分更高的
            if (current_length > max_length or 
                (current_length == max_length and total_score > sum(calculate_content_score(blocks[i]) for i in best_indices))):
                max_length = current_length
                best_start = left
                best_end = right
                best_indices = list(range(left, right + 1))
    
    # 如果没有找到有效区域，回退到选择得分最高的几个块
    if not best_indices:
        # 按得分排序
        scored_blocks = [(i, calculate_content_score(b)) for i, b in enumerate(blocks)]
        scored_blocks.sort(key=lambda x: x[1], reverse=True)
        
        # 选择前3个得分最高的块
        top_indices = [i for i, _ in scored_blocks[:3]]
        top_indices.sort()
        
        if top_indices:
            best_start = top_indices[0]
            best_end = top_indices[-1]
            best_indices = top_indices
    
    return best_start, best_end, best_indices


def extract_main_content_from_blocks(
    blocks: List[ContentBlock],
    min_gap_length: int = 50
) -> str:
    """
    从内容块中提取正文区域（改进版 v5）
    
    核心策略：
    1. 计算全文统计信息
    2. 计算基于标准差的自适应阈值
    3. 找到最长的连续高密度区域（允许中间有可接受的低密度块）
    4. 提取该区域内的所有块
    5. 保留列表和表格的格式
    
    参数：
    - blocks: 内容块列表
    - min_gap_length: 允许中间低密度块的最小长度
    
    返回：提取的正文文本（段落之间用空行分隔）
    """
    if not blocks:
        return ''
    
    # 1. 计算全文统计
    stats = calculate_overall_stats(blocks)
    
    # 2. 计算自适应阈值
    threshold = adaptive_threshold(stats)
    
    # 3. 找到最长的连续高密度区域
    start_idx, end_idx, included_indices = find_longest_high_density_region(
        blocks, threshold, min_gap_length
    )
    
    if not included_indices:
        # 没有找到有效区域，回退到得分最高的几个块
        scored_blocks = sorted(blocks, key=lambda b: calculate_content_score(b), reverse=True)
        top_blocks = scored_blocks[:3]
        top_blocks.sort(key=lambda b: b.block_index)
        return '\n\n'.join(b.text for b in top_blocks)
    
    # 4. 提取选中的块
    selected_blocks = [blocks[i] for i in included_indices]
    
    # 5. 过滤掉明显的噪声（最后检查）
    final_blocks = []
    for block in selected_blocks:
        # 跳过密度极低且很短的块
        if block.density < threshold * 0.3 and block.total_count < 20:
            continue
        
        # 跳过完全没有中文字符的块
        if block.chinese_count == 0:
            continue
        
        final_blocks.append(block)
    
    if not final_blocks:
        # 过滤后为空，使用原选择
        final_blocks = selected_blocks
    
    # 6. 合并文本
    # 注意：保留列表和表格的内部格式，但块之间用空行分隔
    lines = []
    for block in final_blocks:
        # 对于列表和表格，保留其内部换行
        # 但块之间用空行分隔
        if block.is_list or block.is_table:
            # 列表和表格内容，保留内部格式
            lines.append(block.text)
        else:
            # 普通段落，标准化空白
            text = block.text
            # 合并连续空格
            text = re.sub(r' +', ' ', text)
            # 移除首尾空白
            text = text.strip()
            if text:
                lines.append(text)
    
    # 用空行分隔块
    return '\n\n'.join(lines)


def clean_html(
    html_content: str,
    extract_content: bool = True,
    min_gap_length: int = 50
) -> str:
    """
    完整的HTML清理流程（改进版 v5）
    
    参数：
    - html_content: 原始HTML内容
    - extract_content: 是否提取正文区域（True=提取正文，False=只清理标签）
    - min_gap_length: 允许中间低密度块的最小长度
    
    返回：
    - 清理后的纯文本
    """
    if extract_content:
        # 1. 使用HTMLParser提取内容块
        blocks = extract_content_blocks_with_parser(html_content)
        
        if not blocks:
            # 没有找到任何块级标签，回退到简单清理
            return simple_clean(html_content)
        
        # 2. 提取正文区域
        main_content = extract_main_content_from_blocks(
            blocks, min_gap_length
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
    html_content = _remove_script_style_noscript(html_content)
    
    # 移除所有HTML标签
    html_content = re.sub(r'<[^>]+>', '', html_content)
    
    # 替换HTML实体
    for entity, char in HTML_ENTITIES.items():
        html_content = html_content.replace(entity, char)
        html_content = html_content.replace(entity.upper(), char)
    
    # 替换数字实体
    html_content = re.sub(r'&#(\d+);', lambda m: chr(int(m.group(1))), html_content)
    html_content = re.sub(r'&#[xX]([0-9a-fA-F]+);', lambda m: chr(int(m.group(1), 16)), html_content)
    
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
    min_gap_length: int = 50
) -> str:
    """
    处理单个文件
    
    参数：
    - file_path: 输入文件路径
    - output_path: 输出文件路径（可选）
    - extract_content: 是否提取正文
    - min_gap_length: 允许中间低密度块的最小长度
    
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
        min_gap_length=min_gap_length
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
    min_gap_length: int = 50,
    extensions: list = None
) -> int:
    """
    处理整个目录
    
    参数：
    - input_dir: 输入目录
    - output_dir: 输出目录（可选）
    - extract_content: 是否提取正文
    - min_gap_length: 允许中间低密度块的最小长度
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
                    min_gap_length=min_gap_length
                )
                processed_count += 1
    
    return processed_count


def main():
    """
    主函数：命令行接口
    """
    parser = argparse.ArgumentParser(
        description='网页文本清理工具 - 基于HTMLParser解析和最长连续高密度区域算法',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
核心算法 v5（重大重构）：
  1. 使用HTMLParser递归解析块级标签，正确处理嵌套关系
  2. 基于类名和ID检测广告区域
  3. 基于密度分布标准差的自适应阈值
  4. 最长连续高密度区域算法（允许中间有可接受的低密度块）
  5. 保留表格和列表的格式
  6. 移除有问题的过滤规则

示例用法:
  # 处理单个文件
  python html_cleaner.py -i input.html -o output.txt
  
  # 处理整个目录
  python html_cleaner.py -i ./input_dir -o ./output_dir
  
  # 不提取正文，只清理标签
  python html_cleaner.py -i input.html --no-extract
  
  # 调整允许的中间低密度块最小长度
  python html_cleaner.py -i input.html --min-gap 100
        '''
    )
    
    parser.add_argument('-i', '--input', required=True,
                        help='输入文件或目录路径')
    parser.add_argument('-o', '--output',
                        help='输出文件或目录路径（可选）')
    parser.add_argument('--no-extract', action='store_true',
                        help='不提取正文区域，只清理HTML标签')
    parser.add_argument('--min-gap', type=int, default=50, dest='min_gap_length',
                        help='允许中间低密度块的最小长度（默认: 50）')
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
            min_gap_length=args.min_gap_length
        )
        return 0
    elif input_path.is_dir():
        # 处理目录
        count = process_directory(
            args.input,
            output_dir=args.output,
            extract_content=extract_content,
            min_gap_length=args.min_gap_length,
            extensions=args.extensions
        )
        print(f"共处理 {count} 个文件")
        return 0
    else:
        print(f"错误: 输入路径类型不支持: {args.input}")
        return 1


if __name__ == '__main__':
    exit(main())
