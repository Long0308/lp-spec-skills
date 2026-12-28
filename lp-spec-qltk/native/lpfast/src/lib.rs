//! Lõi nhanh của lp-spec-qltk. Chỉ dùng thư viện chuẩn, gọi qua ctypes.
//!
//! `lp_segments` đọc thẳng luồng nội dung trang PDF (đã bung nén) và trả các đoạn thẳng nhìn thấy được,
//! trùng với `arch._segments_py` (đi qua `page.get_cdrawings()` của PyMuPDF). Gặp thứ chưa đọc được (khối Form,
//! màu ngoài G/RG/K, mẫu tô) thì trả mã âm để phía Python quay về đường chậm, không đoán.

mod quant;

use std::panic;

type P = (f32, f32);
type M = [f32; 6];

const REFUSE_XOBJECT: i64 = -2;
const REFUSE_COLOR: i64 = -3;
const REFUSE_SYNTAX: i64 = -4;

fn mul(a: &M, b: &M) -> M {
    [
        a[0] * b[0] + a[1] * b[2],
        a[0] * b[1] + a[1] * b[3],
        a[2] * b[0] + a[3] * b[2],
        a[2] * b[1] + a[3] * b[3],
        a[4] * b[0] + a[5] * b[2] + b[4],
        a[4] * b[1] + a[5] * b[3] + b[5],
    ]
}

fn at(m: &M, x: f32, y: f32) -> P {
    (x * m[0] + y * m[2] + m[4], x * m[1] + y * m[3] + m[5])
}

/// Lệnh dựng đường, giữ toạ độ gốc: ma trận lấy lúc tô, như MuPDF.
#[derive(Clone, Copy)]
enum Cmd {
    Move(f32, f32),
    Line(f32, f32),
    Curve(f32, f32),
    Rect(f32, f32, f32, f32),
    Close,
}

#[derive(Default)]
struct Path {
    cmds: Vec<Cmd>,
    cur: P,
    begin: P,
}

impl Path {
    fn move_to(&mut self, x: f32, y: f32) {
        if let Some(Cmd::Move(..)) = self.cmds.last() {
            self.cmds.pop();
        }
        self.cmds.push(Cmd::Move(x, y));
        self.cur = (x, y);
        self.begin = self.cur;
    }
    fn line_to(&mut self, x: f32, y: f32) {
        match self.cmds.last() {
            None => return,
            Some(Cmd::Move(..)) => {}
            Some(_) if self.cur == (x, y) => return, // đoạn dài 0 giữa đường: MuPDF bỏ
            _ => {}
        }
        self.cmds.push(Cmd::Line(x, y));
        self.cur = (x, y);
    }
    fn curve_to(&mut self, x: f32, y: f32) {
        if self.cmds.is_empty() {
            return;
        }
        self.cmds.push(Cmd::Curve(x, y));
        self.cur = (x, y);
    }
    fn rect(&mut self, x: f32, y: f32, w: f32, h: f32) {
        if let Some(Cmd::Move(..)) = self.cmds.last() {
            self.cmds.pop();
        }
        self.cmds.push(Cmd::Rect(x, y, x + w, y + h));
        self.cur = (x, y);
        self.begin = self.cur;
    }
    fn close(&mut self) {
        match self.cmds.last() {
            None | Some(Cmd::Close) | Some(Cmd::Rect(..)) => return,
            _ => {}
        }
        self.cmds.push(Cmd::Close);
        self.cur = self.begin;
    }
    fn clear(&mut self) {
        self.cmds.clear();
    }
}

#[derive(Clone, Copy, PartialEq)]
enum Item {
    Line(P, P),
    Rect(f32, f32, f32, f32),
}

/// Dựng lại danh sách nét như thiết bị "lineart" của PyMuPDF: bốn đoạn khép kín thành tứ giác (bỏ), hình chữ nhật thành một mục.
#[derive(Default)]
struct Lineart {
    items: Vec<Item>,
    last: P,
    first: P,
    have_move: bool,
    count: u32,
}

impl Lineart {
    fn walk(&mut self, path: &Path, m: &M) {
        self.items.clear();
        self.count = 0;
        self.have_move = false;
        for c in &path.cmds {
            match *c {
                Cmd::Move(x, y) => self.mv(at(m, x, y)),
                Cmd::Line(x, y) => self.ln(at(m, x, y)),
                Cmd::Curve(x, y) => {
                    self.count = 0;
                    self.last = at(m, x, y);
                }
                Cmd::Rect(x0, y0, x1, y1) => {
                    self.mv(at(m, x0, y0));
                    self.ln(at(m, x1, y0));
                    self.ln(at(m, x1, y1));
                    self.ln(at(m, x0, y1));
                    self.close();
                }
                Cmd::Close => self.close(),
            }
        }
    }
    fn mv(&mut self, p: P) {
        self.last = p;
        self.first = p;
        self.have_move = true;
        self.count = 0;
    }
    fn ln(&mut self, p: P) {
        self.items.push(Item::Line(self.last, p));
        self.last = p;
        self.count += 1;
        if self.count == 4 {
            let n = self.items.len();
            if let (Item::Line(a, _), Item::Line(_, b)) = (self.items[n - 4], self.items[n - 1]) {
                if a == b {
                    self.items.truncate(n - 4);
                    self.count = 0;
                }
            }
        }
    }
    fn close(&mut self) {
        if self.count == 3 && self.as_rect() {
            return;
        }
        self.count = 0;
        if self.have_move {
            if self.last != self.first {
                self.items.push(Item::Line(self.last, self.first));
                self.last = self.first;
            }
            self.have_move = false;
        }
    }
    fn as_rect(&mut self) -> bool {
        self.count = 0;
        let n = self.items.len();
        if let (Item::Line(ll, lr), Item::Line(ur, ul)) = (self.items[n - 3], self.items[n - 1]) {
            if ll.1 != lr.1 || ll.0 != ul.0 || ur.1 != ul.1 || ur.0 != lr.0 {
                return false;
            }
            self.items.truncate(n - 3);
            self.items.push(if ul.1 < lr.1 { Item::Rect(ul.0, ul.1, lr.0, lr.1) } else { Item::Rect(ll.0, ll.1, ur.0, ur.1) });
            return true;
        }
        false
    }
}

/// Chuỗi đoạn nối đuôi; từ ba lần rẽ liền cùng phía (3 đến 50 độ) là nét cong, bỏ.
struct Chains {
    least: f64,
    chain: Vec<[f64; 4]>,
    out: Vec<f64>,
}

impl Chains {
    fn keep(&mut self, s: [f64; 4]) {
        if (s[2] - s[0]).hypot(s[3] - s[1]) >= self.least {
            self.out.extend_from_slice(&s);
        }
    }
    fn push(&mut self, s: [f64; 4]) {
        if let Some(l) = self.chain.last() {
            if (s[0] - l[2]).abs() > 0.3 || (s[1] - l[3]).abs() > 0.3 {
                self.flush();
            }
        }
        self.chain.push(s);
    }
    fn flush(&mut self) {
        let c = std::mem::take(&mut self.chain);
        let n = c.len();
        let mut curved = vec![false; if n < 4 { 0 } else { n }];
        if n >= 4 {
            let a: Vec<f64> = c.iter().map(|s| (s[3] - s[1]).atan2(s[2] - s[0])).collect();
            let t: Vec<f64> = (0..n - 1).map(|k| ((a[k + 1] - a[k]).to_degrees() + 180.0).rem_euclid(360.0) - 180.0).collect();
            let mut k = 0;
            while k < t.len() {
                let mut j = k;
                while j < t.len() && t[j].abs() > 3.0 && t[j].abs() < 50.0 && t[j] * t[k] > 0.0 {
                    j += 1;
                }
                if j - k >= 3 {
                    curved[k..=j].iter_mut().for_each(|v| *v = true);
                }
                k = j.max(k + 1);
            }
        }
        for (q, s) in c.iter().enumerate() {
            if n < 4 || !curved[q] {
                self.keep(*s);
            }
        }
        self.chain = c;
        self.chain.clear();
    }
    fn item(&mut self, it: Item) {
        match it {
            Item::Line(a, b) => self.push([a.0 as f64, a.1 as f64, b.0 as f64, b.1 as f64]),
            Item::Rect(x0, y0, x1, y1) => {
                self.flush();
                let (x0, y0, x1, y1) = (x0 as f64, y0 as f64, x1 as f64, y1 as f64);
                for s in [[x0, y0, x1, y0], [x1, y0, x1, y1], [x0, y1, x1, y1], [x0, y0, x0, y1]] {
                    self.keep(s);
                }
            }
        }
    }
}

fn space(c: u8) -> bool {
    matches!(c, 0 | 9 | 10 | 12 | 13 | 32)
}
fn delim(c: u8) -> bool {
    matches!(c, b'(' | b')' | b'<' | b'>' | b'[' | b']' | b'{' | b'}' | b'/' | b'%')
}

fn number(t: &[u8]) -> Option<f32> {
    let (mut neg, mut int, mut scale, mut dot, mut any) = (false, 0f64, 1f64, false, false);
    for (i, &c) in t.iter().enumerate() {
        match c {
            b'-' if i == 0 => neg = true,
            b'+' if i == 0 => {}
            b'0'..=b'9' => {
                any = true;
                int = int * 10.0 + (c - b'0') as f64;
                if dot {
                    scale *= 10.0;
                }
            }
            b'.' if !dot => dot = true,
            _ => return None,
        }
    }
    if !any {
        return None;
    }
    let v = (int / scale) as f32;
    Some(if neg { -v } else { v })
}

#[derive(Clone, Copy)]
struct State {
    m: M,
    white: bool,
}

fn run(src: &[u8], page: M, least: f64, images: &[&[u8]]) -> Result<Vec<f64>, i64> {
    let n = src.len();
    let mut i = 0;
    let mut nums: Vec<f32> = Vec::with_capacity(16);
    let mut name: &[u8] = b"";
    let mut gs = State { m: page, white: false };
    let mut stack: Vec<State> = Vec::new();
    let mut path = Path::default();
    let mut art = Lineart::default();
    let mut ch = Chains { least, chain: Vec::new(), out: Vec::new() };
    while i < n {
        let c = src[i];
        if space(c) {
            i += 1;
            continue;
        }
        match c {
            b'%' => {
                while i < n && src[i] != 10 && src[i] != 13 {
                    i += 1;
                }
                continue;
            }
            b'(' => {
                let mut deep = 0;
                while i < n {
                    match src[i] {
                        b'\\' => i += 1,
                        b'(' => deep += 1,
                        b')' => deep -= 1,
                        _ => {}
                    }
                    i += 1;
                    if deep == 0 {
                        break;
                    }
                }
                continue;
            }
            b'<' => {
                if i + 1 < n && src[i + 1] == b'<' {
                    i += 2;
                } else {
                    while i < n && src[i] != b'>' {
                        i += 1;
                    }
                    i += 1;
                }
                continue;
            }
            b'>' | b'[' | b']' | b'{' | b'}' | b')' => {
                i += 1;
                continue;
            }
            b'/' => {
                let a = i + 1;
                i += 1;
                while i < n && !space(src[i]) && !delim(src[i]) {
                    i += 1;
                }
                name = &src[a..i];
                continue;
            }
            _ => {}
        }
        let a = i;
        while i < n && !space(src[i]) && !delim(src[i]) {
            i += 1;
        }
        let t = &src[a..i];
        if c.is_ascii_digit() || matches!(c, b'-' | b'+' | b'.') {
            nums.push(number(t).ok_or(REFUSE_SYNTAX)?);
            continue;
        }
        let k = nums.len();
        let need = |v: usize| if k >= v { Ok(k - v) } else { Err(REFUSE_SYNTAX) };
        let mut paint = false;
        match t {
            b"m" => {
                let q = need(2)?;
                path.move_to(nums[q], nums[q + 1]);
            }
            b"l" => {
                let q = need(2)?;
                path.line_to(nums[q], nums[q + 1]);
            }
            b"c" => {
                let q = need(6)?;
                path.curve_to(nums[q + 4], nums[q + 5]);
            }
            b"v" | b"y" => {
                let q = need(4)?;
                path.curve_to(nums[q + 2], nums[q + 3]);
            }
            b"re" => {
                let q = need(4)?;
                path.rect(nums[q], nums[q + 1], nums[q + 2], nums[q + 3]);
            }
            b"h" => path.close(),
            b"S" | b"B" | b"B*" => paint = true,
            b"s" | b"b" | b"b*" => {
                path.close();
                paint = true;
            }
            b"f" | b"F" | b"f*" | b"n" => path.clear(),
            b"q" => stack.push(gs),
            b"Q" => {
                if let Some(s) = stack.pop() {
                    gs = s;
                }
            }
            b"cm" => {
                let q = need(6)?;
                gs.m = mul(&[nums[q], nums[q + 1], nums[q + 2], nums[q + 3], nums[q + 4], nums[q + 5]], &gs.m);
            }
            b"G" => gs.white = nums[need(1)?] > 0.92,
            b"RG" => {
                let q = need(3)?;
                gs.white = nums[q].min(nums[q + 1]).min(nums[q + 2]) > 0.92;
            }
            b"K" => {
                let q = need(4)?;
                let v = nums[q..q + 4].iter().cloned().fold(0f32, f32::max);
                if v > 0.02 && v < 0.2 {
                    return Err(REFUSE_COLOR); // gần trắng: phải qua bảng màu mới biết
                }
                gs.white = v <= 0.02;
            }
            b"CS" => match name {
                b"DeviceRGB" | b"DeviceGray" | b"DeviceCMYK" => gs.white = false,
                _ => return Err(REFUSE_COLOR),
            },
            b"SC" | b"SCN" => match k {
                1 => gs.white = nums[0] > 0.92,
                3 => gs.white = nums[0].min(nums[1]).min(nums[2]) > 0.92,
                _ => return Err(REFUSE_COLOR),
            },
            b"Do" => {
                if !images.contains(&name) {
                    return Err(REFUSE_XOBJECT);
                }
            }
            b"BI" => {
                while i + 2 < n && !(space(src[i]) && src[i + 1] == b'I' && src[i + 2] == b'D') {
                    i += 1;
                }
                i += 4;
                while i + 3 < n && !(space(src[i]) && src[i + 1] == b'E' && src[i + 2] == b'I' && space(src[i + 3])) {
                    i += 1;
                }
                i += 3;
            }
            _ => {}
        }
        if paint {
            if !gs.white {
                art.walk(&path, &gs.m);
                for &it in &art.items {
                    ch.item(it);
                }
            }
            path.clear();
        }
        nums.clear();
    }
    ch.flush();
    Ok(ch.out)
}

/// Trả số đoạn (>= 0) và con trỏ tới 4 số f64 mỗi đoạn; mã âm là từ chối. Gọi `lp_free` khi dùng xong.
/// `images`: tên các XObject là ảnh, cách nhau bằng byte 0.
///
/// # Safety
/// Con trỏ và độ dài phải trỏ vào vùng nhớ hợp lệ trong suốt lời gọi.
#[no_mangle]
pub unsafe extern "C" fn lp_segments(src: *const u8, len: usize, m: *const f32, least: f64, images: *const u8, images_len: usize, out: *mut *mut f64) -> i64 {
    let src = std::slice::from_raw_parts(src, len);
    let m = std::slice::from_raw_parts(m, 6);
    let page: M = [m[0], m[1], m[2], m[3], m[4], m[5]];
    let names = std::slice::from_raw_parts(images, images_len);
    let names: Vec<&[u8]> = names.split(|&c| c == 0).filter(|s| !s.is_empty()).collect();
    match panic::catch_unwind(|| run(src, page, least, &names)) {
        Ok(Ok(v)) => {
            let n = v.len() / 4;
            *out = Box::into_raw(v.into_boxed_slice()) as *mut f64;
            n as i64
        }
        Ok(Err(e)) => e,
        Err(_) => -1,
    }
}

/// Bảng màu `colors` màu cho ảnh RGB `pixels` điểm: ghi 3 byte mỗi màu vào `palette` (sáng tới tối) và chỉ số màu của từng điểm vào `index`.
/// Trả số màu dùng; mã âm là từ chối.
///
/// # Safety
/// `rgb` dài `pixels * 3`, `palette` dài `colors * 3`, `index` dài `pixels`, hợp lệ trong suốt lời gọi.
#[no_mangle]
pub unsafe extern "C" fn lp_quantize(rgb: *const u8, pixels: usize, colors: u32, palette: *mut u8, index: *mut u8) -> i32 {
    if colors == 0 || colors > 256 || rgb.is_null() || palette.is_null() || index.is_null() {
        return -2;
    }
    let rgb = std::slice::from_raw_parts(rgb, pixels * 3);
    let pal = std::slice::from_raw_parts_mut(palette, colors as usize * 3);
    let idx = std::slice::from_raw_parts_mut(index, pixels);
    match panic::catch_unwind(panic::AssertUnwindSafe(|| quant::quantize(rgb, colors as usize, pal, idx))) {
        Ok(n) => n as i32,
        Err(_) => -1,
    }
}

/// # Safety
/// `p`, `n` phải là cặp do `lp_segments` trả về và chỉ trả một lần.
#[no_mangle]
pub unsafe extern "C" fn lp_free(p: *mut f64, n: usize) {
    drop(Box::from_raw(std::ptr::slice_from_raw_parts_mut(p, n * 4)));
}
