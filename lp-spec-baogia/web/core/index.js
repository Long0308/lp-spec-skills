'use strict';
// Điểm vào của thư mục lõi: require('./web/core') trả về lõi tính giá.
// Node từ bản 21 coi đối số của `node --test` là đường dẫn/mẫu glob chứ không duyệt thư mục,
// nên `node --test web/core/` nạp file này như một tệp kiểm thử; khi đó chạy luôn bộ test của lõi.
const core = require('./bao-gia-core.js');

module.exports = core;

if (require.main === module) {
  require('./bao-gia-core.test.js');
  require('./bao-gia-roadmap.test.js');
  require('./bao-gia-store.test.js');
  require('./bao-gia-static.test.js');
  require('./bao-gia-shape.test.js');
}
