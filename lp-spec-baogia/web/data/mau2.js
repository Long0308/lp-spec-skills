// Dữ liệu dự án cho lõi báo giá. Sinh tự động từ du_an/<mã>.py bằng scripts/xuat_web.py — không sửa tay.
(function (g) {
  var d = {
    "ma": "mau2",
    "ten": "DỰ ÁN MẪU 2 — NHÀ HỖN HỢP NHỎ (THÁP N)",
    "dia_diem": "Địa chỉ minh hoạ, không có thật",
    "lod": "LOD 300",
    "nguon_dien_tich": "Bảng diện tích minh hoạ của dự án mẫu 2",
    "khoi": [
      {
        "ten": "Hầm",
        "vai_tro": "ham"
      },
      {
        "ten": "Thương mại",
        "vai_tro": "de"
      },
      {
        "ten": "Văn phòng",
        "vai_tro": "thap"
      }
    ],
    "thap": [
      {
        "ten": "N",
        "truong": "can_n"
      }
    ],
    "tang": [
      {
        "ten": "Hầm 1",
        "khoi": "Hầm",
        "nhom": "Hầm 1",
        "dt_tmdv": 0,
        "dt_can_ho": 0,
        "dt_pccc": 0,
        "dt_san": 600,
        "can_n": 0
      },
      {
        "ten": "Tầng 1",
        "khoi": "Thương mại",
        "nhom": "Tầng 1",
        "dt_tmdv": 300,
        "dt_can_ho": 0,
        "dt_pccc": 100,
        "dt_san": 400,
        "can_n": 0
      },
      {
        "ten": "Tầng 2",
        "khoi": "Văn phòng",
        "nhom": "Tầng 2, 3",
        "dt_tmdv": 0,
        "dt_can_ho": 270,
        "dt_pccc": 30,
        "dt_san": 300,
        "can_n": 3
      },
      {
        "ten": "Tầng 3",
        "khoi": "Văn phòng",
        "nhom": "Tầng 2, 3",
        "dt_tmdv": 0,
        "dt_can_ho": 270,
        "dt_pccc": 30,
        "dt_san": 300,
        "can_n": 3
      }
    ],
    "he_co_dien": [
      {
        "ma": "CT",
        "ten": "Layout - Plumbing modeling",
        "nhan": "Cấp thoát nước"
      },
      {
        "ma": "TG",
        "ten": "Layout - MVAC modeling",
        "nhan": "ĐHKK và thông gió"
      },
      {
        "ma": "CC",
        "ten": "Layout - FF modeling",
        "nhan": "Phòng cháy chữa cháy"
      },
      {
        "ma": "DI",
        "ten": "Layout - Electrical modeling",
        "nhan": "Điện"
      },
      {
        "ma": "DN",
        "ten": "Layout - ELV modeling",
        "nhan": "Điện nhẹ"
      }
    ],
    "don_gia": {
      "KT": {
        "ten": "Dựng mô hình Kiến trúc",
        "gia_tri": 1000,
        "dvt": "đ/m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "KC": {
        "ten": "Dựng mô hình Kết cấu",
        "gia_tri": 500,
        "dvt": "đ/m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "CT": {
        "ten": "MEP – Cấp thoát nước",
        "gia_tri": 800,
        "dvt": "đ/m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "TG": {
        "ten": "MEP – ĐHKK và thông gió",
        "gia_tri": 700,
        "dvt": "đ/m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "CC": {
        "ten": "MEP – Phòng cháy chữa cháy",
        "gia_tri": 600,
        "dvt": "đ/m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "DI": {
        "ten": "MEP – Điện",
        "gia_tri": 900,
        "dvt": "đ/m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "DN": {
        "ten": "MEP – Điện nhẹ (ELV)",
        "gia_tri": 400,
        "dvt": "đ/m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "XD": {
        "ten": "Xử lý xung đột (combine, báo cáo va chạm, sửa mô hình)",
        "gia_tri": 300,
        "dvt": "đ/m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "CB": {
        "ten": "Bản vẽ combine MEPF đệ trình",
        "gia_tri": 200,
        "dvt": "đ/m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "TD": {
        "ten": "Combine trục đứng (một tháp)",
        "gia_tri": 2000000,
        "dvt": "đ/gói",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "SL_TD": {
        "ten": "Số gói trục đứng",
        "gia_tri": 1,
        "dvt": "gói",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "LOAI_CAN": {
        "ten": "Phương án 2 – số loại căn không dựng MEP bên trong",
        "gia_tri": 1,
        "dvt": "loại",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "GIA_CAN": {
        "ten": "Phương án 2 – giá trị MEP trong một loại căn (giảm trừ)",
        "gia_tri": 200000,
        "dvt": "đ/loại",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "COPY_CAN": {
        "ten": "Phương án 2 – sao chép căn điển hình ra các tầng (giảm trừ)",
        "gia_tri": 150000,
        "dvt": "đ/gói",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "SL_COPY": {
        "ten": "Phương án 2 – số gói sao chép căn điển hình",
        "gia_tri": 1,
        "dvt": "gói",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "K_THUE": {
        "ten": "Phương án 2 – tỷ lệ giảm đơn giá MEP trên diện tích thương mại khối thương mại",
        "gia_tri": 0.5,
        "dvt": "tỷ lệ",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "VAT": {
        "ten": "Thuế GTGT",
        "gia_tri": 0.08,
        "dvt": "tỷ lệ",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "PKT": {
        "ten": "Phòng kỹ thuật tách gói riêng (dòng Technical Room modeling trên form)",
        "gia_tri": 0,
        "dvt": "đ/gói",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "SO_LAN_SUA": {
        "ten": "Số lần chỉnh sửa theo ý kiến trình duyệt đã gồm trong giá",
        "gia_tri": 1,
        "dvt": "lần",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "MEP_CHOT": {
        "ten": "Số chốt cho tổng 5 hệ cơ điện (dòng Kiểm so với số này)",
        "gia_tri": 3400,
        "dvt": "đ/m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "VAT_MAX": {
        "ten": "Thuế suất GTGT tối đa hợp lệ (kiểm tra nhập ô VAT và dòng Kiểm thuế suất)",
        "gia_tri": 0.2,
        "dvt": "tỷ lệ",
        "trang_thai": "Quy ước"
      },
      "DT_CHOT": {
        "ten": "Tổng diện tích sàn tính giá đã chốt (dòng Kiểm diện tích ở DIEN_TICH so TỔNG CỘNG với số này)",
        "gia_tri": 1600,
        "dvt": "m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      }
    },
    "muc": [
      {
        "ma": "A",
        "loai": "kien_truc",
        "ten": "MÔ HÌNH KIẾN TRÚC, KẾT CẤU TOÀN CÔNG TRÌNH"
      },
      {
        "ma": "B",
        "loai": "co_dien",
        "ten": "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN PHẦN HẦM",
        "khoi": "Hầm"
      },
      {
        "ma": "C",
        "loai": "co_dien",
        "ten": "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN PHẦN THƯƠNG MẠI (TẦNG 1)",
        "khoi": "Thương mại"
      },
      {
        "ma": "D",
        "loai": "co_dien",
        "ten": "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN PHẦN VĂN PHÒNG THÁP N (TẦNG 2 - 3)",
        "khoi": "Văn phòng"
      },
      {
        "ma": "E",
        "loai": "truc_dung",
        "ten": "COMBINE TRỤC ĐỨNG"
      }
    ],
    "ten_muc": {
      "A": "MÔ HÌNH KIẾN TRÚC, KẾT CẤU TOÀN CÔNG TRÌNH",
      "B": "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN PHẦN HẦM",
      "C": "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN PHẦN THƯƠNG MẠI (TẦNG 1)",
      "D": "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN PHẦN VĂN PHÒNG THÁP N (TẦNG 2 - 3)",
      "E": "COMBINE TRỤC ĐỨNG"
    },
    "phuong_an": [
      {
        "so": 1,
        "ten": "Dựng mô hình toàn bộ",
        "mo_ta": "Mô hình Kiến trúc, Kết cấu và cơ điện 5 hệ ở toàn bộ các khu vực.",
        "phoi_hop": false,
        "giam_tru": false
      },
      {
        "so": 2,
        "ten": "Phối hợp, MEP rút gọn trong căn",
        "mo_ta": "Mô hình Kiến trúc, Kết cấu toàn công trình; cơ điện 5 hệ ở hầm, hành lang, trục, phòng máy; không dựng cơ điện bên trong căn; có xung đột, combine và trục đứng.",
        "phoi_hop": true,
        "giam_tru": true
      }
    ],
    "phuong_an_goc": 1,
    "lich_thanh_toan": [
      {
        "dot": 1,
        "noi_dung": "Tạm ứng khi ký hợp đồng",
        "loai": "Tạm ứng",
        "nguong_thuc_hien": 0,
        "ty_le": 0.4
      },
      {
        "dot": 2,
        "noi_dung": "Bàn giao mô hình",
        "loai": "Thanh toán",
        "nguong_thuc_hien": 0.6,
        "ty_le": 0.4
      },
      {
        "dot": 3,
        "noi_dung": "Quyết toán sau chỉnh sửa",
        "loai": "Thanh toán",
        "nguong_thuc_hien": 1,
        "ty_le": 0.2
      }
    ],
    "ghi_chu_lich": "Ba đợt 40 % / 40 % / 20 % là số minh hoạ; nhập lại theo hợp đồng thật.",
    "lo_trinh": {
      "bo_mon": [
        {
          "ma": "KT",
          "ten": "Kiến trúc"
        },
        {
          "ma": "KC",
          "ten": "Kết cấu"
        },
        {
          "ma": "CT",
          "ten": "Cấp thoát nước"
        },
        {
          "ma": "TG",
          "ten": "ĐHKK và thông gió"
        },
        {
          "ma": "CC",
          "ten": "Phòng cháy chữa cháy"
        },
        {
          "ma": "DI",
          "ten": "Điện"
        },
        {
          "ma": "DN",
          "ten": "Điện nhẹ (ELV)"
        },
        {
          "ma": "XD",
          "ten": "Xung đột + combine"
        }
      ],
      "buoc": [
        {
          "ten": "Khởi động: kick-off, kế hoạch thực hiện BIM, đánh giá hồ sơ đầu vào",
          "can_cu": "Mục minh hoạ",
          "dvt": null,
          "loai_kl": null,
          "nguon_kl": null,
          "bo_mon": [],
          "buoc_truoc": null,
          "dot_thanh_toan": 1
        },
        {
          "ten": "A. Mô hình Kiến trúc, Kết cấu toàn công trình",
          "can_cu": "Mục minh hoạ",
          "dvt": "m²",
          "loai_kl": "area",
          "nguon_kl": {
            "loai": "tong_dt"
          },
          "bo_mon": [
            "KT",
            "KC"
          ],
          "buoc_truoc": 1,
          "dot_thanh_toan": null
        },
        {
          "ten": "B. Mô hình cơ điện hầm",
          "can_cu": "Mục minh hoạ",
          "dvt": "m²",
          "loai_kl": "area",
          "nguon_kl": {
            "loai": "dt_khoi",
            "khoi": "Hầm"
          },
          "bo_mon": [
            "CT",
            "TG",
            "CC",
            "DI",
            "DN"
          ],
          "buoc_truoc": 2,
          "dot_thanh_toan": null
        },
        {
          "ten": "C. Mô hình cơ điện khối thương mại tầng 1",
          "can_cu": "Mục minh hoạ",
          "dvt": "m²",
          "loai_kl": "area",
          "nguon_kl": {
            "loai": "dt_khoi",
            "khoi": "Thương mại"
          },
          "bo_mon": [
            "CT",
            "TG",
            "CC",
            "DI",
            "DN"
          ],
          "buoc_truoc": 3,
          "dot_thanh_toan": null
        },
        {
          "ten": "D. Mô hình cơ điện khối văn phòng tầng 2 - 3",
          "can_cu": "Mục minh hoạ",
          "dvt": "m²",
          "loai_kl": "area",
          "nguon_kl": {
            "loai": "dt_khoi",
            "khoi": "Văn phòng"
          },
          "bo_mon": [
            "CT",
            "TG",
            "CC",
            "DI",
            "DN"
          ],
          "buoc_truoc": 4,
          "dot_thanh_toan": null
        },
        {
          "ten": "E. Combine trục đứng tháp N (chỉ có ở phương án 2)",
          "can_cu": "Mục minh hoạ",
          "dvt": "gói",
          "loai_kl": "package",
          "nguon_kl": {
            "loai": "don_gia",
            "ma": "SL_TD"
          },
          "bo_mon": [
            "XD"
          ],
          "buoc_truoc": 5,
          "dot_thanh_toan": null
        },
        {
          "ten": "Kiểm tra chất lượng mô hình, bàn giao và trình duyệt",
          "can_cu": "Mục minh hoạ",
          "dvt": null,
          "loai_kl": null,
          "nguon_kl": null,
          "bo_mon": [],
          "buoc_truoc": 6,
          "dot_thanh_toan": 2
        },
        {
          "ten": "Chỉnh sửa theo ý kiến trình duyệt, bàn giao lần cuối",
          "can_cu": "Mục minh hoạ",
          "dvt": null,
          "loai_kl": null,
          "nguon_kl": null,
          "bo_mon": [],
          "buoc_truoc": 7,
          "dot_thanh_toan": 3
        }
      ],
      "ngay_nghi_toi_da": 20
    }
  };
  if (typeof module !== 'undefined' && module.exports) { module.exports = d; }
  g.LP_DU_AN = g.LP_DU_AN || {};
  g.LP_DU_AN[d.ma] = d;
})(typeof globalThis !== 'undefined' ? globalThis : this);
