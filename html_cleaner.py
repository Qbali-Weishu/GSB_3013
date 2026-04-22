#!/usr/bin/env python3
"""
网页文本清理工具 - 从HTML文件中提取纯净的可读文本
功能：
1. 剥离HTML标签、CSS样式、JavaScript代码
2. 合并多余空白行和空格
3. 基于连续中文字符密度识别并提取正文区域
"""

import re
import os
import argparse
from pathlib import Path
from collections import defaultdict


def remove_script_style(html_content):
    """
    移除HTML中的<script>和<style>标签及其内容
    """
    # 移除script标签及其内容
    html_content = re.sub(r'<script\b[^<]*(?:(?!<\/script>)<[^<]*)*<\/script>',
                          '', html_content, flags=re.IGNORECASE | re.DOTALL)
    # 移除style标签及其内容
    html_content = re.sub(r'<style\b[^<]*(?:(?!<\/style>)<[^<]*)*<\/style>',
                          '', html_content, flags=re.IGNORECASE | re.DOTALL)
    # 移除noscript标签及其内容
    html_content = re.sub(r'<noscript\b[^<]*(?:(?!<\/noscript>)<[^<]*)*<\/noscript>',
                          '', html_content, flags=re.IGNORECASE | re.DOTALL)
    return html_content


def remove_html_tags(html_content):
    """
    移除所有HTML标签
    """
    # 移除HTML注释
    html_content = re.sub(r'<!--[\s\S]*?-->', '', html_content)
    # 移除DOCTYPE声明
    html_content = re.sub(r'<!DOCTYPE[^>]+>', '', html_content, flags=re.IGNORECASE)
    # 移除所有标签
    html_content = re.sub(r'<[^>]+>', '', html_content)
    return html_content


def remove_html_entities(text):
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


def normalize_whitespace(text):
    """
    标准化空白字符：合并多余空格，处理换行
    """
    # 替换各种空白字符为普通空格
    text = re.sub(r'[\t\r\f\v]+', ' ', text)
    # 合并连续空格
    text = re.sub(r' +', ' ', text)
    # 处理换行：多个换行合并为一个
    text = re.sub(r'\n\s*\n', '\n\n', text)
    # 移除行首行尾空格
    lines = text.split('\n')
    lines = [line.strip() for line in lines]
    text = '\n'.join(lines)
    # 再次合并连续空行
    text = re.sub(r'\n{3,}', '\n\n', text)
    # 移除首尾空行
    text = text.strip()
    return text


def chinese_char_density(text):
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


def is_likely_noise(para):
    """
    判断段落是否可能是噪声（导航、广告、推荐链接等）
    
    改进版：不再简单地因为包含关键词就标记为噪声
    而是考虑：
    1. 噪声关键词的数量和密度
    2. 段落的整体长度
    3. 特征模式（如价格格式、电话号码等）
    """
    # 短段落更容易是噪声
    para_length = len(para)
    
    # 非常短的段落（少于15字符）且包含导航/广告关键词，更可能是噪声
    short_noise_keywords = [
        '首页', '新闻', '体育', '娱乐', '科技', '财经', '汽车', '房产', '教育',
        '健康', '生活', '时尚', '旅游', '美食', '游戏', '动漫', '音乐', '视频',
        '分类A', '分类B', '分类C', '分类D', 'JavaScript', 'Python', '前端开发',
        '后端架构', '人工智能', '机器学习', '数据分析', '云计算', '大数据',
        '网络安全', '微信', '微博', 'QQ', 'LinkedIn'
    ]
    
    # 如果是短段落（<20字符）且只包含短噪声关键词，标记为噪声
    if para_length < 20:
        for keyword in short_noise_keywords:
            if para.strip() == keyword:
                return True
    
    # 特征模式检测（这些是强噪声特征）
    # 检查价格格式（如 ¥99 或 2999元 或 原价3999）
    if re.search(r'¥\d+', para) or re.search(r'\d+元', para) or re.search(r'原价\d+', para):
        # 但如果是很长的段落且只包含少量价格，可能不是噪声
        # 检查价格相关关键词密度
        price_keywords = ['价格', '原价', '现价', '¥', '元', '起', '折', '限时特惠']
        price_count = sum(1 for kw in price_keywords if kw in para)
        if price_count >= 2:
            return True
    
    # 检查电话号码格式
    if re.search(r'\d{3,4}[-\s]?\d{7,8}', para):
        return True
    
    # 检查ICP备案号格式
    if re.search(r'ICP备\d+号', para) or re.search(r'京公网安备', para):
        return True
    
    # 检查版权信息
    if '版权所有' in para or 'Copyright' in para or '©' in para:
        # 短段落包含版权信息，标记为噪声
        if para_length < 50:
            return True
    
    # 检查联系方式
    contact_keywords = ['电话：', '邮箱：', '地址：', '邮编：', '工作时间：']
    contact_count = sum(1 for kw in contact_keywords if kw in para)
    if contact_count >= 2:
        return True
    
    # 检查强广告短语
    # 注意：长段落可能只是在讨论广告，而不是真正的广告
    strong_ad_phrases = [
        '立即购买', '点击查看', '了解详情', '免费试听', '立即下载', 
        '领取优惠券', '限时特惠', '广告代码', '赞助商', '新用户专享',
        '注册即送', '扫描二维码', '分享到微信', '分享到微博', '分享到QQ',
        'App Store下载', 'Google Play下载'
    ]
    
    # 对于短段落（<80字符），严格检查
    if para_length < 80:
        for phrase in strong_ad_phrases:
            if phrase in para:
                return True
        
        # 短段落包含"广告"关键词，可能是广告
        if '广告' in para:
            return True
        
        # 短段落包含"下载"且包含"APP"或"应用"，可能是广告
        if '下载' in para and ('APP' in para or '应用' in para):
            return True
    elif para_length < 200:
        # 中等长度段落（80-200字符），需要更多广告特征
        # 先检查是否有讨论性语境（表明是在讨论广告而不是真正的广告）
        discussion_context = [
            '具有以下特点', '通过分析这些特征', '通常具有', '往往包含',
            '需要能够', '我们可以', '以下特点', '这些特征'
        ]
        has_discussion = False
        for context in discussion_context:
            if context in para:
                has_discussion = True
                break
        
        ad_feature_count = 0
        
        # 检查强广告短语
        for phrase in strong_ad_phrases:
            if phrase in para:
                ad_feature_count += 1
        
        # 检查价格格式
        if re.search(r'¥\d+', para) or re.search(r'\d+元', para):
            ad_feature_count += 1
        
        # 检查"原价X，现价Y"这种典型广告模式
        if re.search(r'原价\d+.*现价\d+', para):
            ad_feature_count += 2
        
        # 如果有讨论性语境，需要更多特征才标记为噪声
        if has_discussion:
            # 有讨论性语境，可能是在讨论广告，需要更多特征
            if ad_feature_count >= 5:
                return True
        else:
            # 中等段落需要至少3个广告特征才标记为噪声（之前是2个）
            if ad_feature_count >= 3:
                return True
    else:
        # 对于长段落（>=200字符），需要更多广告特征才标记为噪声
        # 因为长段落可能只是在讨论广告（如"广告具有以下特征..."）
        # 使用特征密度而不是绝对数量
        ad_feature_count = 0
        
        # 检查强广告短语
        for phrase in strong_ad_phrases:
            if phrase in para:
                ad_feature_count += 1
        
        # 检查价格格式
        if re.search(r'¥\d+', para) or re.search(r'\d+元', para):
            ad_feature_count += 1
        
        # 检查"原价X，现价Y"这种典型广告模式
        if re.search(r'原价\d+.*现价\d+', para):
            ad_feature_count += 2
        
        # 长段落需要更高的特征密度
        # 特征数 / 段落长度 > 0.02 才考虑是广告
        # 或者特征数 >= 5
        feature_density = ad_feature_count / para_length if para_length > 0 else 0
        if ad_feature_count >= 5 or (ad_feature_count >= 3 and feature_density > 0.015):
            return True
    
    # 检查导航/页脚的强特征
    navigation_patterns = [
        '关于我们 |', '联系方式 |', '隐私政策 |', '服务条款 |', '网站地图 |',
        '首页 >', '新闻 >', '国内新闻 >'
    ]
    for pattern in navigation_patterns:
        if pattern in para:
            return True
    
    # 检查标签/分享特征
    tag_share_patterns = [
        '标签：', '相关标签：', '热门标签：', '分享到：'
    ]
    for pattern in tag_share_patterns:
        if pattern in para:
            # 短段落标记为噪声
            if para_length < 80:
                return True
    
    # 检查推荐/热门文章特征（这些是强噪声特征）
    # 例如："热门文章一：..." 或 "推荐文章二：..." 或 "相关文章一：..."
    article_patterns = [
        r'热门文章[一二三四五六七八九十\d]+[：:]',
        r'推荐文章[一二三四五六七八九十\d]+[：:]',
        r'相关文章[一二三四五六七八九十\d]+[：:]',
        r'相关推荐[一二三四五六七八九十\d]*[：:]',
        r'热门推荐[一二三四五六七八九十\d]*[：:]'
    ]
    for pattern in article_patterns:
        if re.search(pattern, para):
            return True
    
    # 检查段落是否主要由"热门文章X：..."或"推荐文章X：..."或"相关文章X：..."组成
    # 例如："热门文章一：这是一个标题\n热门文章二：另一个标题"
    article_line_pattern = r'(热门文章|推荐文章|相关文章|相关推荐)[一二三四五六七八九十\d]*[：：]'
    matches = re.findall(article_line_pattern, para)
    if len(matches) >= 2:
        return True
    
    # 检查标签云/热门标签列表
    # 例如："JavaScript\nPython\n前端开发\n后端架构" 或 "JavaScript Python 前端开发"
    tag_keywords = [
        'JavaScript', 'Python', 'Java', 'C++', 'C#', 'Go', 'Rust', 'PHP', 'Ruby', 'Swift',
        '前端开发', '后端架构', '人工智能', '机器学习', '深度学习', '数据分析', '数据科学',
        '云计算', '大数据', '网络安全', '移动开发', 'Web开发', '数据库', 'DevOps',
        '微信', '微博', 'QQ', 'LinkedIn', 'Twitter', 'Facebook', 'GitHub'
    ]
    
    # 检查是否包含多个标签关键词（至少3个）
    tag_count = 0
    for keyword in tag_keywords:
        # 使用单词边界来匹配完整的单词/短语
        if re.search(r'(^|\s|[\n，,])' + re.escape(keyword) + r'($|\s|[\n，,])', para):
            tag_count += 1
    
    # 如果包含至少3个标签关键词，且段落不长于200字符，标记为噪声
    if tag_count >= 3 and para_length <= 200:
        # 但需要排除真正的正文（如果段落很长且有完整的句子）
        # 检查是否有完整的句子（包含句号、问号、感叹号等）
        has_complete_sentence = re.search(r'[。？！\.\?!]', para)
        if not has_complete_sentence:
            return True
    
    return False


def extract_main_content(text, min_density=0.4, min_block_size=30, min_total_paragraphs=2):
    """
    基于连续中文字符密度提取正文区域
    改进版算法：
    1. 提高密度阈值和最小段落长度
    2. 使用总段落数而不是连续段落数（允许被少量噪声打断）
    3. 过滤噪声关键词
    4. 优先选择最长的正文块
    
    参数：
    - min_density: 最小中文字符密度阈值（默认0.4）
    - min_block_size: 最小文本块大小（默认30字符）
    - min_total_paragraphs: 最小正文段落总数（默认为2）
    
    返回：
    - 提取的正文文本
    """
    # 按段落分割
    paragraphs = text.split('\n\n')
    
    # 计算每个段落的中文字符密度
    paragraph_info = []
    for i, para in enumerate(paragraphs):
        chinese_count, total_count, density = chinese_char_density(para)
        
        # 判断是否是噪声
        is_noise = is_likely_noise(para)
        
        # 判断是否是正文候选：密度够高、长度够长、且不是噪声
        is_content = (
            density >= min_density and 
            total_count >= min_block_size and 
            not is_noise
        )
        
        paragraph_info.append({
            'index': i,
            'text': para,
            'chinese_count': chinese_count,
            'total_count': total_count,
            'density': density,
            'is_noise': is_noise,
            'is_content': is_content
        })
    
    # 收集所有正文候选段落
    content_paragraphs = [
        info for info in paragraph_info 
        if info['is_content']
    ]
    
    # 如果有足够多的正文段落，按长度排序选择最长的
    if len(content_paragraphs) >= min_total_paragraphs:
        # 按段落长度排序（从长到短）
        content_paragraphs.sort(key=lambda x: x['total_count'], reverse=True)
        
        # 选择最长的几个，但保持原始顺序
        selected_indices = {info['index'] for info in content_paragraphs[:10]}
        
        # 按原始顺序收集选中的段落
        result = []
        for info in paragraph_info:
            if info['index'] in selected_indices:
                result.append(info['text'])
        
        return '\n\n'.join(result)
    elif len(content_paragraphs) > 0:
        # 如果正文段落数量不够，尝试找单个长段落
        long_paragraphs = [
            info for info in paragraph_info 
            if (info['density'] >= min_density and 
                info['total_count'] >= min_block_size * 2 and 
                not info['is_noise'])
        ]
        
        if long_paragraphs:
            long_paragraphs.sort(key=lambda x: x['total_count'], reverse=True)
            return '\n\n'.join([info['text'] for info in long_paragraphs[:5]])
        else:
            # 最后尝试：找最长的几个非噪声段落
            non_noise_paragraphs = [
                info for info in paragraph_info 
                if not info['is_noise'] and info['total_count'] >= 20
            ]
            
            if non_noise_paragraphs:
                # 按长度排序，取最长的几个
                non_noise_paragraphs.sort(key=lambda x: x['total_count'], reverse=True)
                return '\n\n'.join([info['text'] for info in non_noise_paragraphs[:5]])
            else:
                # 如果还是没有，返回原始文本（但过滤掉明显的噪声）
                clean_paragraphs = [
                    info['text'] for info in paragraph_info 
                    if not info['is_noise']
                ]
                if clean_paragraphs:
                    return '\n\n'.join(clean_paragraphs)
                else:
                    return text
    else:
        # 没有找到正文候选段落
        # 尝试找最长的几个非噪声段落
        non_noise_paragraphs = [
            info for info in paragraph_info 
            if not info['is_noise'] and info['total_count'] >= 20
        ]
        
        if non_noise_paragraphs:
            non_noise_paragraphs.sort(key=lambda x: x['total_count'], reverse=True)
            return '\n\n'.join([info['text'] for info in non_noise_paragraphs[:5]])
        else:
            # 返回过滤掉噪声的文本
            clean_paragraphs = [
                info['text'] for info in paragraph_info 
                if not info['is_noise']
            ]
            if clean_paragraphs:
                return '\n\n'.join(clean_paragraphs)
            else:
                return text


def clean_html(html_content, extract_content=True, min_density=0.4, min_block_size=30, min_total_paragraphs=2):
    """
    完整的HTML清理流程
    
    参数：
    - html_content: 原始HTML内容
    - extract_content: 是否提取正文区域
    - min_density: 正文提取的最小中文字符密度（默认0.4）
    - min_block_size: 最小文本块大小（默认30字符）
    - min_total_paragraphs: 最小正文段落总数（默认2）
    
    返回：
    - 清理后的纯文本
    """
    # 1. 移除script和style标签及其内容
    text = remove_script_style(html_content)
    
    # 2. 移除HTML标签
    text = remove_html_tags(text)
    
    # 3. 替换HTML实体
    text = remove_html_entities(text)
    
    # 4. 标准化空白字符
    text = normalize_whitespace(text)
    
    # 5. 提取正文区域（可选）
    if extract_content:
        text = extract_main_content(text, min_density=min_density, min_block_size=min_block_size, min_total_paragraphs=min_total_paragraphs)
    
    return text


def process_file(file_path, output_path=None, extract_content=True, min_density=0.4, min_block_size=30, min_total_paragraphs=2):
    """
    处理单个文件
    
    参数：
    - file_path: 输入文件路径
    - output_path: 输出文件路径（可选）
    - extract_content: 是否提取正文
    - min_density: 最小密度阈值（默认0.4）
    - min_block_size: 最小文本块大小（默认30字符）
    - min_total_paragraphs: 最小正文段落总数（默认2）
    
    返回：
    - 清理后的文本内容
    """
    # 读取文件
    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
        html_content = f.read()
    
    # 清理文本
    clean_text = clean_html(html_content, extract_content=extract_content, min_density=min_density, min_block_size=min_block_size, min_total_paragraphs=min_total_paragraphs)
    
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


def process_directory(input_dir, output_dir=None, extract_content=True, min_density=0.4, 
                      min_block_size=30, min_total_paragraphs=2, extensions=None):
    """
    处理整个目录
    
    参数：
    - input_dir: 输入目录
    - output_dir: 输出目录（可选）
    - extract_content: 是否提取正文
    - min_density: 最小密度阈值（默认0.4）
    - min_block_size: 最小文本块大小（默认30字符）
    - min_total_paragraphs: 最小正文段落总数（默认2）
    - extensions: 要处理的文件扩展名列表（默认: ['.html', '.htm', '.txt']）
    
    返回：
    - 处理的文件数
    """
    if extensions is None:
        extensions = ['.html', '.htm', '.txt']
    
    input_path = Path(input_dir)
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
                process_file(file_path, output_path=output_path, 
                             extract_content=extract_content, min_density=min_density,
                             min_block_size=min_block_size, min_total_paragraphs=min_total_paragraphs)
                processed_count += 1
    
    return processed_count


def main():
    """
    主函数：命令行接口
    """
    parser = argparse.ArgumentParser(
        description='网页文本清理工具 - 从HTML文件中提取纯净的可读文本',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog='''
示例用法:
  # 处理单个文件
  python html_cleaner.py -i input.html -o output.txt
  
  # 处理整个目录
  python html_cleaner.py -i ./input_dir -o ./output_dir
  
  # 不提取正文，只清理标签
  python html_cleaner.py -i input.html --no-extract
  
  # 调整正文提取密度阈值
  python html_cleaner.py -i input.html --density 0.5
  
  # 调整最小段落大小
  python html_cleaner.py -i input.html --block-size 50
        '''
    )
    
    parser.add_argument('-i', '--input', required=True, 
                        help='输入文件或目录路径')
    parser.add_argument('-o', '--output', 
                        help='输出文件或目录路径（可选）')
    parser.add_argument('--no-extract', action='store_true',
                        help='不提取正文区域，只清理HTML标签')
    parser.add_argument('-d', '--density', type=float, default=0.4,
                        help='正文提取的最小中文字符密度阈值 (默认: 0.4)')
    parser.add_argument('--block-size', type=int, default=30,
                        help='最小文本块大小（字符数）(默认: 30)')
    parser.add_argument('--min-paragraphs', type=int, default=2, dest='min_total_paragraphs',
                        help='最小正文段落总数 (默认: 2)')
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
        process_file(args.input, output_path=args.output,
                     extract_content=extract_content, min_density=args.density,
                     min_block_size=args.block_size, min_total_paragraphs=args.min_total_paragraphs)
        return 0
    elif input_path.is_dir():
        # 处理目录
        count = process_directory(args.input, output_dir=args.output,
                                  extract_content=extract_content, 
                                  min_density=args.density,
                                  min_block_size=args.block_size,
                                  min_total_paragraphs=args.min_total_paragraphs,
                                  extensions=args.extensions)
        print(f"共处理 {count} 个文件")
        return 0
    else:
        print(f"错误: 输入路径类型不支持: {args.input}")
        return 1


if __name__ == '__main__':
    exit(main())
