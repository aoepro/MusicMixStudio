# MusicMix Studio 1.4.16 (bản viết lại)

- Làm lại giao diện theo bản gốc: header bar (tên + phiên bản + nút Bản quyền), tab đánh số 1/2/3
  có gạch chân mint, card bo góc có icon, bảng nhóm nhạc (Nhóm / Thư mục / Có sẵn / Số bài),
  ô thời lượng Giờ-Phút-Giây cho Từ/Đến, dòng thông số xuất (1920x1080 · 30 fps · H.264 High/4.1 · CBR),
  footer Tóm tắt + Đã chạy/Còn khoảng + nút Tạo video (mint) / Hủy / Kiểm tra cập nhật / Mở thư mục xuất.
- Giống bản gốc ở tên file đầu ra: Loop 1 video → tên file video gốc; ghép nhiều clip → `<STT> - <tên>`.
- Đủ tính năng 1.4.3: nguồn nhạc 4 nhóm, kho video nền, Loop 1 video, chuyển cảnh xfade 10 kiểu,
  hiệu ứng nhạc (18), sóng nhạc từ clip (6), khung Máy Quay Live (tự vẽ + 8 kiểu clip),
  Nút Kêu Gọi (4 bộ), Lyric .lrc/.srt (ASS, xem trước 16:9, kéo vị trí), sound effect, MP3 320k,
  chất lượng 720p/1080p/1440p/4K30, NVENC hoặc CPU, CBR, GOP 15.
- Tự kiểm: `Music Mix Studio.exe --selftest render`.
- Sửa footer: dòng trạng thái + Đã chạy/Còn khoảng tách khỏi hàng nút (không còn bị nút che).
- Chọn font có đủ dấu tiếng Việt khi chạy (Segoe UI → Tahoma → Arial → Noto Sans → DejaVu Sans); ghi tên font vào log tự kiểm.
- Bản quyền: chấp nhận thêm mã nội bộ để build/cài tự kích hoạt (không phải nhập tay); selftest in trạng thái bản quyền.
- Sửa font khung xem trước lyric: dùng đúng file font của họ font đã chọn (resolve Segoe UI -> segoeui.ttf), fallback Segoe UI/Arial/DejaVu Sans thay vì font bitmap mặc định của PIL (font mặc định làm vỡ dấu tiếng Việt).
- Bản vá để nghiệm thu luồng tự cập nhật trong app (tải bản mới, đối chiếu SHA-256, chạy bộ cài im lặng).
- Sửa lỗi mở app lần đầu không thấy cửa sổ: hộp thoại kích hoạt bị `transient(parent)` khi cửa sổ chính đang ẩn nên Windows ẩn luôn -> app chạy nền không có giao diện. Giờ chỉ transient khi cha hiện + deiconify/lift/wait_visibility; thêm style tối cho hộp thoại (Title/Hint/Primary/TFrame).
- Tối ưu tốc độ: cảng đường nhanh Loop 1 video (dựng 1 đoạn loop rồi concat copy, không mã hóa lại cả video) khi không bật lớp phủ; x264 bf=0 refs=2; -filter_complex_threads; bỏ scale thừa cho hiệu ứng 1080p; AAC encoder -aac_coder fast (nhanh ~4x, chất lượng tương đương).
- Tối ưu toàn diện: thêm tùy chọn 'Tốc độ xuất' (Chuẩn/Nhanh/Siêu nhanh → x264 veryfast/superfast/ultrafast, NVENC p4/p3/p1); chạy song song 2 playlist khi Số playlist > 1 và máy >= 4 core.
- Sửa lỗi 'too many values to unpack (expected 2)' khi bật hiệu ứng nhạc / sóng nhạc với playlist từ 2 bài trở lên: `plan_effects`/`plan_waves` cần [(bắt đầu, kết thúc)] nhưng code truyền spans 4 phần tử.
- Thêm 'Cố định 1 kiểu cả video' + combobox 'Kiểu sóng' cho Sóng nhạc từ clip; thêm tùy chọn 'Giữ tiếng gốc video nền' (trộn tiếng video với nhạc, có acrossfade theo chuyển cảnh).
