// Dữ liệu dự án cho lõi báo giá. Sinh tự động từ du_an/<mã>.py bằng scripts/xuat_web.py — không sửa tay.
(function (g) {
  var d = {
    "ma": "mau",
    "ten": "DỰ ÁN MẪU — TÒA NHÀ HỖN HỢP MINH HOẠ (THÁP A + THÁP B)",
    "dia_diem": "Địa chỉ minh hoạ, không có thật",
    "lod": "LOD 300",
    "nguon_dien_tich": "Bảng diện tích minh hoạ của dự án mẫu",
    "khoi": [
      {
        "ten": "Hầm",
        "vai_tro": "ham"
      },
      {
        "ten": "Chân đế",
        "vai_tro": "de"
      },
      {
        "ten": "Thân tháp",
        "vai_tro": "thap"
      },
      {
        "ten": "Mái kỹ thuật",
        "vai_tro": "mai"
      }
    ],
    "thap": [
      {
        "ten": "A",
        "truong": "can_a"
      },
      {
        "ten": "B",
        "truong": "can_b"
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
        "dt_san": 1000,
        "can_a": 0,
        "can_b": 0
      },
      {
        "ten": "Tầng 1",
        "khoi": "Chân đế",
        "nhom": "Tầng 1",
        "dt_tmdv": 500,
        "dt_can_ho": 200,
        "dt_pccc": 100,
        "dt_san": 800,
        "can_a": 0,
        "can_b": 0
      },
      {
        "ten": "Tầng 2",
        "khoi": "Chân đế",
        "nhom": "Tầng 2",
        "dt_tmdv": 400,
        "dt_can_ho": 200,
        "dt_pccc": 100,
        "dt_san": 700,
        "can_a": 0,
        "can_b": 0
      },
      {
        "ten": "Tầng 3",
        "khoi": "Thân tháp",
        "nhom": "Tầng 3, 4",
        "dt_tmdv": 0,
        "dt_can_ho": 450,
        "dt_pccc": 50,
        "dt_san": 500,
        "can_a": 4,
        "can_b": 3
      },
      {
        "ten": "Tầng 4",
        "khoi": "Thân tháp",
        "nhom": "Tầng 3, 4",
        "dt_tmdv": 0,
        "dt_can_ho": 450,
        "dt_pccc": 50,
        "dt_san": 500,
        "can_a": 4,
        "can_b": 3
      },
      {
        "ten": "Tầng 5",
        "khoi": "Thân tháp",
        "nhom": "Tầng 5",
        "dt_tmdv": 0,
        "dt_can_ho": 225,
        "dt_pccc": 25,
        "dt_san": 250,
        "can_a": 2,
        "can_b": 2
      },
      {
        "ten": "Mái",
        "khoi": "Mái kỹ thuật",
        "nhom": "Mái",
        "dt_tmdv": 0,
        "dt_can_ho": 0,
        "dt_pccc": 0,
        "dt_san": 250,
        "can_a": 0,
        "can_b": 0
      }
    ],
    "he_co_dien": [
      {
        "ma": "P",
        "ten": "Layout - Plumbing modeling",
        "nhan": "Cấp thoát nước"
      },
      {
        "ma": "F",
        "ten": "Layout - FF modeling",
        "nhan": "Phòng cháy chữa cháy"
      },
      {
        "ma": "M",
        "ten": "Layout - MVAC modeling",
        "nhan": "ĐHKK và thông gió"
      },
      {
        "ma": "E",
        "ten": "Layout - Electrical modeling",
        "nhan": "Điện, điện nhẹ"
      }
    ],
    "don_gia": {
      "KT": {
        "ten": "Dựng mô hình Kiến trúc",
        "gia_tri": 2000,
        "dvt": "đ/m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "KC": {
        "ten": "Dựng mô hình Kết cấu",
        "gia_tri": 1000,
        "dvt": "đ/m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "P": {
        "ten": "MEP – Cấp thoát nước (PD)",
        "gia_tri": 3000,
        "dvt": "đ/m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "M": {
        "ten": "MEP – ĐHKK và thông gió (ACMV)",
        "gia_tri": 3000,
        "dvt": "đ/m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "F": {
        "ten": "MEP – Phòng cháy chữa cháy (FP)",
        "gia_tri": 2000,
        "dvt": "đ/m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "E": {
        "ten": "MEP – Điện, điện nhẹ (E/ELV)",
        "gia_tri": 2000,
        "dvt": "đ/m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "XD": {
        "ten": "Xử lý xung đột (combine, báo cáo va chạm, sửa mô hình)",
        "gia_tri": 1000,
        "dvt": "đ/m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "CB": {
        "ten": "Bản vẽ combine MEPF đệ trình",
        "gia_tri": 500,
        "dvt": "đ/m² sàn",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "TD": {
        "ten": "Combine trục đứng (một tháp)",
        "gia_tri": 10000000,
        "dvt": "đ/gói",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "SL_TD": {
        "ten": "Số gói trục đứng",
        "gia_tri": 2,
        "dvt": "gói",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "LOAI_CAN": {
        "ten": "Option 2 – số loại căn hộ không dựng MEP bên trong",
        "gia_tri": 2,
        "dvt": "loại",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "GIA_CAN": {
        "ten": "Option 2 – giá trị MEP trong một loại căn (giảm trừ)",
        "gia_tri": 500000,
        "dvt": "đ/loại",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "COPY_CAN": {
        "ten": "Option 2 – sao chép căn điển hình ra các tầng (giảm trừ)",
        "gia_tri": 750000,
        "dvt": "đ/gói",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "SL_COPY": {
        "ten": "Option 2 – số gói sao chép căn điển hình",
        "gia_tri": 2,
        "dvt": "gói",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "K_THUE": {
        "ten": "Option 2 – tỷ lệ giảm đơn giá MEP trên diện tích thương mại dịch vụ khối chân đế",
        "gia_tri": 0.5,
        "dvt": "tỷ lệ",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "VAT": {
        "ten": "Thuế GTGT",
        "gia_tri": 0.1,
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
        "gia_tri": 2,
        "dvt": "lần",
        "trang_thai": "GIẢ ĐỊNH"
      },
      "MEP_CHOT": {
        "ten": "Số chốt cho tổng 4 hệ cơ điện (dòng Kiểm so với số này)",
        "gia_tri": 10000,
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
        "gia_tri": 4000,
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
        "ten": "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN PHẦN CHÂN ĐẾ (TẦNG 1 - 2)",
        "khoi": "Chân đế"
      },
      {
        "ma": "D",
        "loai": "co_dien",
        "ten": "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN PHẦN THÂN THÁP A + B (TẦNG 3 - 5)",
        "khoi": "Thân tháp"
      },
      {
        "ma": "E",
        "loai": "co_dien",
        "ten": "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN MÁI KỸ THUẬT",
        "khoi": "Mái kỹ thuật"
      },
      {
        "ma": "F",
        "loai": "truc_dung",
        "ten": "COMBINE TRỤC ĐỨNG"
      }
    ],
    "ten_muc": {
      "A": "MÔ HÌNH KIẾN TRÚC, KẾT CẤU TOÀN CÔNG TRÌNH",
      "B": "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN PHẦN HẦM",
      "C": "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN PHẦN CHÂN ĐẾ (TẦNG 1 - 2)",
      "D": "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN PHẦN THÂN THÁP A + B (TẦNG 3 - 5)",
      "E": "MÔ HÌNH HỆ THỐNG CƠ ĐIỆN MÁI KỸ THUẬT",
      "F": "COMBINE TRỤC ĐỨNG"
    },
    "phuong_an": [
      {
        "so": 1,
        "ten": "BIM theo chuẩn Nhà thầu",
        "mo_ta": "Mô hình Kiến trúc, Kết cấu và cơ điện 4 hệ toàn công trình; kiểm soát xung đột, bản vẽ combine MEPF và combine trục đứng.",
        "phoi_hop": true,
        "giam_tru": false
      },
      {
        "so": 2,
        "ten": "MEP hành lang, trục, phòng máy",
        "mo_ta": "Mô hình Kiến trúc, Kết cấu toàn công trình; cơ điện 4 hệ ở hầm, mái, hành lang, trục chính, phòng máy; không dựng cơ điện bên trong căn hộ.",
        "phoi_hop": false,
        "giam_tru": true
      },
      {
        "so": 3,
        "ten": "MEP toàn bộ khu vực",
        "mo_ta": "Mô hình Kiến trúc, Kết cấu và cơ điện 4 hệ ở toàn bộ các khu vực.",
        "phoi_hop": false,
        "giam_tru": false
      }
    ],
    "phuong_an_goc": 3,
    "lich_thanh_toan": [
      {
        "dot": 1,
        "noi_dung": "Tạm ứng khi ký hợp đồng",
        "loai": "Tạm ứng",
        "nguong_thuc_hien": 0,
        "ty_le": 0.3
      },
      {
        "dot": 2,
        "noi_dung": "Bàn giao mô hình lần đầu",
        "loai": "Thanh toán",
        "nguong_thuc_hien": 0.5,
        "ty_le": 0.4
      },
      {
        "dot": 3,
        "noi_dung": "Bàn giao mô hình hoàn chỉnh",
        "loai": "Thanh toán",
        "nguong_thuc_hien": 1,
        "ty_le": 0.2
      },
      {
        "dot": 4,
        "noi_dung": "Sau khi chỉnh sửa theo ý kiến trình duyệt",
        "loai": "Thanh toán",
        "nguong_thuc_hien": 1,
        "ty_le": 0.1
      }
    ],
    "ghi_chu_lich": "Bốn đợt 30 % / 40 % / 20 % / 10 % là số minh hoạ; nhập lại theo hợp đồng thật.",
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
          "ma": "P",
          "ten": "Cấp thoát nước (PD)"
        },
        {
          "ma": "M",
          "ten": "ĐHKK và thông gió (ACMV)"
        },
        {
          "ma": "F",
          "ten": "Phòng cháy chữa cháy (FP)"
        },
        {
          "ma": "E",
          "ten": "Điện, điện nhẹ (E/ELV)"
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
            "P",
            "M",
            "F",
            "E"
          ],
          "buoc_truoc": 2,
          "dot_thanh_toan": null
        },
        {
          "ten": "C. Mô hình cơ điện khối chân đế tầng 1 - 2",
          "can_cu": "Mục minh hoạ",
          "dvt": "m²",
          "loai_kl": "area",
          "nguon_kl": {
            "loai": "dt_khoi",
            "khoi": "Chân đế"
          },
          "bo_mon": [
            "P",
            "M",
            "F",
            "E"
          ],
          "buoc_truoc": 3,
          "dot_thanh_toan": null
        },
        {
          "ten": "D. Mô hình cơ điện khối thân tháp tầng 3 - 5",
          "can_cu": "Mục minh hoạ",
          "dvt": "m²",
          "loai_kl": "area",
          "nguon_kl": {
            "loai": "dt_khoi",
            "khoi": "Thân tháp"
          },
          "bo_mon": [
            "P",
            "M",
            "F",
            "E"
          ],
          "buoc_truoc": 4,
          "dot_thanh_toan": null
        },
        {
          "ten": "E. Mô hình cơ điện mái kỹ thuật",
          "can_cu": "Mục minh hoạ",
          "dvt": "m²",
          "loai_kl": "area",
          "nguon_kl": {
            "loai": "dt_khoi",
            "khoi": "Mái kỹ thuật"
          },
          "bo_mon": [
            "P",
            "M",
            "F",
            "E"
          ],
          "buoc_truoc": 5,
          "dot_thanh_toan": null
        },
        {
          "ten": "F. Combine trục đứng tháp A, tháp B (chỉ có ở phương án 1)",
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
          "buoc_truoc": 6,
          "dot_thanh_toan": null
        },
        {
          "ten": "Kiểm tra chất lượng mô hình, bàn giao và trình duyệt",
          "can_cu": "Mục minh hoạ",
          "dvt": null,
          "loai_kl": null,
          "nguon_kl": null,
          "bo_mon": [],
          "buoc_truoc": 7,
          "dot_thanh_toan": 2
        },
        {
          "ten": "Chỉnh sửa theo ý kiến trình duyệt, bàn giao lần cuối",
          "can_cu": "Mục minh hoạ",
          "dvt": null,
          "loai_kl": null,
          "nguon_kl": null,
          "bo_mon": [],
          "buoc_truoc": 8,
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
