# NOTICE

Mã của `lp-spec-qltk` và `lp-spec-baogia` dùng giấy phép MIT, xem `LICENSE`. Tệp này ghi giấy phép của thư viện và công cụ mà hai skill dùng.

## Thư viện Python cài qua PyPI, không sửa mã

Phiên bản ghim ở `lp-spec-qltk/requirements.txt`.

| Thư viện | Giấy phép |
|---|---|
| PyMuPDF | AGPL-3.0 (hoặc giấy phép thương mại của Artifex) |
| opencv-python, numpy, pillow, openpyxl, ezdxf, fastapi, uvicorn, httpx, mcp | MIT, BSD hoặc Apache-2.0 |
| rapidocr, onnxruntime, pyarrow, reportlab | Apache-2.0, MIT, BSD |
| pdf-diff | CC0 |

PyMuPDF dùng AGPL-3.0. Ai phân phối sản phẩm có kèm PyMuPDF, hoặc cho người khác dùng qua mạng, cần đọc điều khoản AGPL hoặc mua giấy phép thương mại của Artifex.

## Công cụ ngoài, không nằm trong kho này

`lp-spec-qltk/scripts/cai_cong_cu.ps1` tải đúng bản đã ghim về máy người dùng. Lõi chỉ gọi chúng qua tiến trình con và đọc JSON, không sửa và không chép mã.

| Công cụ | Giấy phép | Vai trò |
|---|---|---|
| Kentucky-ai/opentakeoff | AGPL-3.0 | đối chứng so revision PDF vector, đọc chữ PDFium |
| daugf2527/maiyulao-cad | AGPL-3.0 | so theo thực thể CAD, đổi DWG sang DXF |
| vslavik/diff-pdf | GPL-2.0 | cổng giống hay khác cho từng cặp tờ |
| red6/pdfcompare | Apache-2.0 | so điểm ảnh |
| wiera987/PDFComp | Apache-2.0 | soi tay hai tờ cạnh nhau |

## Tệp của bên thứ ba có trong kho

| Tệp | Nguồn | Giấy phép |
|---|---|---|
| `lp-spec-qltk/vendor/gsap/*.min.js` | GSAP 3.13.0, GreenSock | GSAP Standard License, https://gsap.com/standard-license |

## Tên và nhãn hiệu

AutoCAD là nhãn hiệu của Autodesk. Claude là nhãn hiệu của Anthropic. Kho này không liên kết với các công ty đó.
