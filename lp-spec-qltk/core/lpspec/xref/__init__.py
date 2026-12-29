# -*- coding: utf-8 -*-
"""lpspec.xref: từ mặt bằng cả tầng dựng ra bộ xref căn hộ nhiều hệ, hành lang nhiều hệ, mặt bằng tổng thể; kiểm từng đối tượng, giao, rà bản phát hành mới.

Cửa vào là `service.XrefMep`; lớp ngoài là lpspec.service.xref_*, dòng lệnh `lpspec xref …`, REST /v1/xref/…, MCP qltk_xref_*. Cách dùng: skill-con/lp-xref-mep/SKILL.md.
"""
__version__ = "1.1.1"                            # nằm trong khoá kho mảnh cắt (parts.py): đổi cách cắt thì phải tăng
