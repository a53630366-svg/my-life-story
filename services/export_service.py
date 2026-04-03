"""DOCX 내보내기 서비스"""

import io
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH


def create_autobiography_docx(project, chapters):
    """자서전을 DOCX 문서로 생성한다.

    Args:
        project: 프로젝트 정보 (dict-like)
        chapters: 챕터 목록 (draft_content 포함)

    Returns:
        BytesIO: DOCX 파일 바이트 스트림
    """
    doc = Document()

    # 기본 스타일 설정
    style = doc.styles['Normal']
    font = style.font
    font.name = 'Malgun Gothic'
    font.size = Pt(11)
    style.paragraph_format.line_spacing = 2.0
    style.paragraph_format.space_after = Pt(6)

    # 페이지 여백
    for section in doc.sections:
        section.top_margin = Cm(3)
        section.bottom_margin = Cm(3)
        section.left_margin = Cm(3)
        section.right_margin = Cm(3)

    # 표지
    doc.add_paragraph('')  # 여백
    doc.add_paragraph('')
    doc.add_paragraph('')
    title_para = doc.add_paragraph()
    title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title_para.add_run(project['title'])
    title_run.font.size = Pt(28)
    title_run.font.bold = True
    title_run.font.color.rgb = RGBColor(74, 59, 124)

    doc.add_paragraph('')
    author_para = doc.add_paragraph()
    author_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    author_run = author_para.add_run(project['author_name'])
    author_run.font.size = Pt(16)
    author_run.font.color.rgb = RGBColor(107, 107, 107)

    doc.add_page_break()

    # 목차
    toc_heading = doc.add_paragraph()
    toc_heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    toc_run = toc_heading.add_run('목 차')
    toc_run.font.size = Pt(18)
    toc_run.font.bold = True
    doc.add_paragraph('')

    for ch in chapters:
        if ch['draft_content']:
            toc_item = doc.add_paragraph()
            toc_item.paragraph_format.space_after = Pt(8)
            run = toc_item.add_run(f"제{ch['chapter_number']}장  {ch['title']}")
            run.font.size = Pt(12)

    doc.add_page_break()

    # 본문
    for ch in chapters:
        if not ch['draft_content']:
            continue

        # 챕터 제목
        chapter_label = doc.add_paragraph()
        label_run = chapter_label.add_run(f"제{ch['chapter_number']}장")
        label_run.font.size = Pt(11)
        label_run.font.color.rgb = RGBColor(74, 59, 124)

        chapter_title = doc.add_paragraph()
        title_run = chapter_title.add_run(ch['title'])
        title_run.font.size = Pt(18)
        title_run.font.bold = True
        chapter_title.paragraph_format.space_after = Pt(24)

        # 챕터 본문
        paragraphs = ch['draft_content'].split('\n')
        for para_text in paragraphs:
            para_text = para_text.strip()
            if para_text:
                p = doc.add_paragraph(para_text)
                p.paragraph_format.first_line_indent = Cm(1)

        doc.add_page_break()

    # BytesIO로 반환
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer
