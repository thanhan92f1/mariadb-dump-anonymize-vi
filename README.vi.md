> [English](README.md) | **Tiếng Việt**

# mariadb-dump-anonymize-vi

`mdanon` đọc tuần tự tệp SQL do `mariadb-dump` tạo ra và thay dữ liệu cá nhân
bằng dữ liệu giả **tiếng Việt** trông như thật, để bạn có thể đưa một cơ sở dữ
liệu "giống production" cho lập trình viên, kiểm thử viên hay một AI agent mà
không phải đưa dữ liệu của người thật.

* Bộ phân tích SQL thực thụ cho đầu ra của `mariadb-dump`: chuỗi trong nháy
  đơn có `\'`, `''`, `\n`, `\0`, `INSERT` nhiều dòng (extended),
  `--complete-insert`, `INSERT IGNORE`, `REPLACE`, `_binary '…'`, `0x…`,
  `NULL`. Câu lệnh không hiểu được sẽ báo lỗi, không bao giờ cho đi qua khi
  mới ẩn danh một nửa.
* Quy tắc theo từng `bảng.cột` viết bằng YAML.
* **Ánh xạ HMAC-SHA256 có tính xác định**: cùng một giá trị gốc luôn ra cùng
  một giá trị giả (với cùng khoá bí mật), nên khoá ngoại và phép nối giữa các
  bảng vẫn đúng. Không có khoá bí mật thì không tính lại được ánh xạ.
* Dữ liệu giả sinh từ danh sách từ viết riêng cho dự án: họ tên (họ + tên đệm
  + tên), số điện thoại (giữ nguyên định dạng: `0…`, `+84 …`, `84…`, giữ cả
  dấu phân cách), e-mail tại `example.com`, dãy 12 chữ số theo cấu trúc CCCD,
  địa chỉ hai cấp (phường/xã + tỉnh/thành phố).
* **Không bao giờ ghi giá trị gốc ra log**: log và thông báo lỗi chỉ có tên
  bảng, tên cột và số đếm.
* Xử lý dạng luồng, bộ nhớ không đổi theo từng câu lệnh; không cần kết nối
  cơ sở dữ liệu.

> Dự án cá nhân độc lập. Không phải sản phẩm chính thức của, và không được
> MariaDB Foundation hay MariaDB plc bảo trợ. MariaDB là nhãn hiệu của
> MariaDB plc / MariaDB Foundation.

## Bắt đầu nhanh

```bash
pip install git+https://github.com/thanhan92f1/mariadb-dump-anonymize-vi@v0.1.0

mariadb-dump --single-transaction shop > shop.sql
export MDANON_SECRET="$(openssl rand -hex 32)"   # giữ bí mật, hoặc bỏ đi sau khi dùng
mdanon --rules rules.yaml shop.sql -o shop-anon.sql
mariadb shop_dev < shop-anon.sql
```

Khoá bí mật được đọc từ biến môi trường (đổi tên bằng `--secret-env`), không
bao giờ từ tham số dòng lệnh. Dùng cùng một khoá cho các bản dump cần nhất
quán với nhau; dùng khoá mới khi không cần.

## Quy tắc

```yaml
version: 1
tables:
  customers:
    full_name: name
    email: email
    phone: phone
    cccd: cccd
    address: address
    note: "null"
    password_hash: hash
  orders:
    customer_email: email   # cùng chiến lược -> cùng giá trị giả -> khoá ngoại vẫn đúng
```

| chiến lược | kết quả |
|---|---|
| `keep` | giữ nguyên (ghi rõ là cột này đã được xem xét) |
| `null` | `NULL` |
| `hash` | 16 ký tự hex của HMAC-SHA256 |
| `name` | `Họ Tên-đệm Tên`, ví dụ `Phạm Ngọc Linh` |
| `phone` | số di động Việt Nam theo định dạng của số gốc |
| `email` | `ten.ho.xxxxxx@example.com` |
| `cccd` | 12 chữ số: mã nơi đăng ký, chữ số thế kỷ/giới tính, năm, 6 chữ số |
| `address` | `Số 12 đường Hoa Sen, Phường An Bình, Huế` |

Giá trị `NULL` luôn giữ là `NULL`. Cột không được liệt kê được chép nguyên,
còn quy tắc nhắc tới cột không tồn tại sẽ báo lỗi (bắt lỗi gõ nhầm). Giá trị
sinh ra trông ngẫu nhiên nhưng không bảo đảm duy nhất; với cột UNIQUE không
gian giá trị đủ lớn (e-mail có 24 bit ngẫu nhiên cộng phần tên) nhưng hãy kiểm
tra khi nhập lại.

## Kiểm thử

* Unit test: các trường hợp khó của bộ phân tích, thoát ký tự hai chiều, kiểm
  tra quy tắc, tính xác định, định dạng, "không có giá trị gốc trong log".
* Kiểm thử khứ hồi trong CI với MariaDB **10.11, 11.4 và 11.8**: tạo lược đồ
  có ràng buộc UNIQUE và FOREIGN KEY cùng 600 dòng, `mariadb-dump` (insert
  nhiều dòng, mỗi dòng một insert, `--complete-insert`), ẩn danh, nhập vào cơ
  sở dữ liệu mới, rồi kiểm tra số dòng, không còn giá trị gốc nào, mọi đơn hàng
  vẫn trỏ đúng khách hàng cũ, và các ràng buộc vẫn thoả.

## Giới hạn

* Chỉ hỗ trợ giá trị literal như `mariadb-dump` ghi ra (không phải SQL tuỳ ý).
* Cột văn bản tự do có thể chứa dữ liệu cá nhân ở bất kỳ dạng nào: hãy dùng
  `null` hoặc `hash` thay vì hy vọng.
* Ẩn danh hoá giảm rủi ro chứ không phải bảo đảm pháp lý. Hãy xem lại những gì
  bạn chia sẻ.

## Giấy phép

MIT — xem [LICENSE](LICENSE).
