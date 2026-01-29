import os
import heapq
import math
import random
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from functools import wraps
from bson.objectid import ObjectId

from flask import (Flask, request, render_template, jsonify, redirect, url_for, flash, abort)
from flask_pymongo import PyMongo
from flask_login import (LoginManager, UserMixin, login_user, logout_user,
                         current_user, login_required)
from flask_bcrypt import Bcrypt
from werkzeug.utils import secure_filename
from PIL import Image
from dotenv import load_dotenv

load_dotenv() # Tải các biến môi trường từ file .env

# --- App Initialization ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Thư mục frontend (chứa templates và static) nằm cùng cấp với backend
FRONTEND_DIR = os.path.join(BASE_DIR, '..', 'frontend')
TEMPLATES_DIR = os.path.join(FRONTEND_DIR, 'templates')
STATIC_DIR = os.path.join(FRONTEND_DIR, 'static')

UPLOAD_FOLDER = os.path.join(STATIC_DIR, 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

# Dùng đường dẫn tương đối cho Flask để tránh lỗi khi chạy ở nhiều môi trường
app = Flask(
    __name__,
    template_folder=os.path.join('..', 'frontend', 'templates'),
    static_folder=os.path.join('..', 'frontend', 'static')
)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'default_fallback_secret_key')
app.config["MONGO_URI"] = os.getenv('MONGO_URI')
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

if not app.config["MONGO_URI"]:
    raise RuntimeError("MONGO_URI is not set in the environment variables.")

mongo = PyMongo(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'info'


@app.template_filter('format_bytes')
def format_bytes_filter(num, decimals: int = 2):
    """Định dạng số byte giống hàm formatBytes ở phía JS.

    Trả về chuỗi như: "120.45 KB", "1.23 MB".
    """
    if num is None:
        return 'N/A'
    try:
        n = float(num)
    except (TypeError, ValueError):
        return str(num)

    if n == 0:
        return '0 Bytes'

    k = 1024.0
    sizes = ['Bytes', 'KB', 'MB', 'GB', 'TB']
    i = int(math.floor(math.log(n, k))) if n > 0 else 0
    i = max(0, min(i, len(sizes) - 1))
    value = n / (k ** i)

    # Giữ 0 chữ số thập phân cho Bytes, còn lại dùng decimals
    if sizes[i] == 'Bytes':
        return f"{int(round(value))} Bytes"
    fmt = f"{value:.{decimals}f} {sizes[i]}"
    return fmt


@app.template_filter('vn_datetime')
def vn_datetime_filter(value, fmt: str = '%Y-%m-%d %H:%M:%S'):
    """Đổi thời gian UTC trong DB sang giờ Việt Nam (UTC+7) khi hiển thị."""
    if not value:
        return ''
    try:
        dt = value
        # Nếu datetime không có tzinfo, coi như đang ở UTC
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        local_dt = dt + timedelta(hours=7)
        return local_dt.strftime(fmt)
    except Exception:
        # Nếu có lỗi, trả về chuỗi mặc định
        return str(value)

# --- Template context processors ---
@app.context_processor
def inject_datetime():
    # Cho phép dùng {{ datetime.utcnow().year }} trong mọi template
    return {'datetime': datetime}

# --- User Model for Flask-Login ---
# Đây không phải là model DB, chỉ là một lớp để Flask-Login hoạt động
class User(UserMixin):
    def __init__(self, user_data):
        self.id = str(user_data['_id'])
        self.username = user_data['username']
        self.password = user_data['password']
        self.role = user_data.get('role', 'user')

# --- User Loader for Flask-Login ---
@login_manager.user_loader
def load_user(user_id):
    user_data = mongo.db.users.find_one({'_id': ObjectId(user_id)})
    if user_data:
        return User(user_data)
    return None

# --- Decorator for Admin Role ---
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            flash('Bạn không có quyền truy cập trang này.', 'danger')
            return redirect(url_for('index'))
        return f(*args, **kwargs)
    return decorated_function

# --- Decorators for Role-based Access ---
def role_required(roles):
    def wrapper(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated or current_user.role not in roles:
                flash('Bạn không có quyền truy cập trang này.', 'danger')
                return redirect(url_for('index'))
            return f(*args, **kwargs)
        return decorated_function
    return wrapper

# --- Compression Logic ---
def _huffman_encode_pixels(pixels):
    if not pixels: return 0
    freq = defaultdict(int)
    for pixel in pixels: freq[pixel] += 1
    heap = [[weight, [symbol, ""]] for symbol, weight in freq.items()]
    heapq.heapify(heap)
    while len(heap) > 1:
        lo, hi = heapq.heappop(heap), heapq.heappop(heap)
        for pair in lo[1:]: pair[1] = '0' + pair[1]
        for pair in hi[1:]: pair[1] = '1' + pair[1]
        heapq.heappush(heap, [lo[0] + hi[0]] + lo[1:] + hi[1:])
    huffman_codes = dict(heapq.heappop(heap)[1:])
    compressed_size_bits = sum(freq[symbol] * len(code) for symbol, code in huffman_codes.items())
    table_size_bits = len(huffman_codes) * (8 + 16)
    return (compressed_size_bits + table_size_bits) / 8


def _quantize_uniform_grayscale(img, levels: int):
    """Lượng tử hóa đều ảnh grayscale về "levels" mức xám.

    Trả về (quantized_image, lookup_table) để có thể dùng lại khi tính toán.
    """
    if levels <= 1:
        levels = 2
    if levels > 256:
        levels = 256

    g_img = img.convert('L')
    step = 256.0 / float(levels)

    # Bảng ánh xạ 256 mức gốc -> mức lượng tử gần nhất
    table = []
    for i in range(256):
        q_idx = int(i / step)
        if q_idx >= levels:
            q_idx = levels - 1
        q_val = int((q_idx + 0.5) * step)
        if q_val < 0:
            q_val = 0
        if q_val > 255:
            q_val = 255
        table.append(q_val)

    q_img = g_img.point(table)
    return q_img


def _image_to_blocks(g_img, block_size: int):
    """Chia ảnh grayscale thành các khối không chồng lấp kích thước block_size x block_size.

    Trả về (danh_sach_khoi, new_w, new_h) sau khi cắt cho vừa bội số của block_size.
    """
    w, h = g_img.size
    if w < block_size or h < block_size:
        return [], 0, 0

    new_w = w - (w % block_size)
    new_h = h - (h % block_size)

    pixels = list(g_img.getdata())
    blocks = []
    for by in range(0, new_h, block_size):
        for bx in range(0, new_w, block_size):
            block = []
            for dy in range(block_size):
                row_start = (by + dy) * w + bx
                block.extend(pixels[row_start: row_start + block_size])
            blocks.append([float(v) for v in block])
    return blocks, new_w, new_h


def _blocks_to_image(blocks, width: int, height: int, block_size: int):
    """Ghép lại ảnh grayscale từ các khối VQ."""
    if not blocks or width <= 0 or height <= 0:
        return None

    img = Image.new('L', (width, height))
    out_pixels = [0] * (width * height)
    blocks_per_row = width // block_size

    for idx, block in enumerate(blocks):
        by = (idx // blocks_per_row) * block_size
        bx = (idx % blocks_per_row) * block_size
        for dy in range(block_size):
            for dx in range(block_size):
                src_idx = dy * block_size + dx
                dst_idx = (by + dy) * width + (bx + dx)
                val = int(round(block[src_idx]))
                if val < 0:
                    val = 0
                if val > 255:
                    val = 255
                out_pixels[dst_idx] = val

    img.putdata(out_pixels)
    return img


def _euclidean_distance2(a, b):
    s = 0.0
    for x, y in zip(a, b):
        d = x - y
        s += d * d
    return s


def _lbg_codebook(vectors, codebook_size: int, epsilon: float = 1.0, max_iter: int = 10, sample_limit: int = 5000):
    """Xây dựng bảng mã (codebook) dùng thuật toán LBG đơn giản."""
    if not vectors or codebook_size <= 0:
        return []

    # Giới hạn số vector dùng để huấn luyện để tránh quá chậm
    train_vectors = vectors
    if len(train_vectors) > sample_limit:
        train_vectors = random.sample(train_vectors, sample_limit)

    dim = len(train_vectors[0])

    # Khởi tạo: một véc-tơ trung bình toàn bộ dữ liệu
    mean = [0.0] * dim
    for v in train_vectors:
        for i, val in enumerate(v):
            mean[i] += val
    n = float(len(train_vectors))
    if n == 0:
        return []
    mean = [m / n for m in mean]

    codebook = [mean]

    # Tách dần cho đến khi đạt kích thước mong muốn
    while len(codebook) < codebook_size:
        new_codebook = []
        for c in codebook:
            plus = [min(255.0, max(0.0, ci + epsilon)) for ci in c]
            minus = [min(255.0, max(0.0, ci - epsilon)) for ci in c]
            new_codebook.append(plus)
            new_codebook.append(minus)
        codebook = new_codebook

        if len(codebook) > codebook_size:
            codebook = codebook[:codebook_size]
            break

        # Lặp phân loại - cập nhật
        for _ in range(max_iter):
            clusters = [[] for _ in codebook]
            for v in train_vectors:
                best_i = 0
                best_d = None
                for i, c in enumerate(codebook):
                    d = _euclidean_distance2(v, c)
                    if best_d is None or d < best_d:
                        best_d = d
                        best_i = i
                clusters[best_i].append(v)

            changed = False
            for i, c in enumerate(codebook):
                if not clusters[i]:
                    continue
                new_c = [0.0] * dim
                for v in clusters[i]:
                    for j, val in enumerate(v):
                        new_c[j] += val
                cnt = float(len(clusters[i]))
                new_c = [nc / cnt for nc in new_c]
                if any(abs(new_c[j] - c[j]) > 0.5 for j in range(dim)):
                    codebook[i] = new_c
                    changed = True
            if not changed:
                break

    return codebook

# --- Routes ---
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        email = request.form.get('email')
        fullName = request.form.get('fullName')

        if mongo.db.users.find_one({'username': username}):
            flash('Tên đăng nhập đã tồn tại.', 'danger')
            return redirect(url_for('register'))
        if email and mongo.db.users.find_one({'email': email}):
            flash('Email đã được sử dụng.', 'danger')
            return redirect(url_for('register'))
        
        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')
        # Mặc định mọi tài khoản mới sẽ có vai trò 'user'
        role = 'user'

        mongo.db.users.insert_one({
            'username': username,
            'password': hashed_password,
            'email': email,
            'fullName': fullName,
            'role': role,
            'status': 'active',
            'createdAt': datetime.utcnow()
        })
        
        flash('Tài khoản đã được tạo thành công! Vui lòng đăng nhập.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        user_data = mongo.db.users.find_one({'username': username})
        
        if user_data and bcrypt.check_password_hash(user_data['password'], password):
            user = User(user_data)
            login_user(user, remember=True)
            flash('Đăng nhập thành công!', 'success')
            next_page = request.args.get('next')
            return redirect(next_page) if next_page else redirect(url_for('index'))
        else:
            flash('Đăng nhập không thành công. Vui lòng kiểm tra lại tên đăng nhập và mật khẩu.', 'danger')
    return render_template('login.html')

@app.route('/logout')
def logout():
    logout_user()
    return redirect(url_for('index'))


@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    user_id = ObjectId(current_user.id)
    user_doc = mongo.db.users.find_one({'_id': user_id})

    if request.method == 'POST':
        email = request.form.get('email')
        fullName = request.form.get('fullName')
        new_password = request.form.get('new_password')
        confirm_password = request.form.get('confirm_password')

        # Kiểm tra email trùng với tài khoản khác
        if email:
            existing_email = mongo.db.users.find_one({
                '_id': {'$ne': user_id},
                'email': email
            })
            if existing_email:
                flash('Email này đã được sử dụng bởi tài khoản khác.', 'danger')
                return redirect(url_for('profile'))

        update_fields = {
            'email': email,
            'fullName': fullName,
        }

        # Xử lý đổi mật khẩu (tùy chọn)
        if new_password or confirm_password:
            if not new_password or new_password != confirm_password:
                flash('Mật khẩu mới và xác nhận mật khẩu không khớp.', 'danger')
                return redirect(url_for('profile'))
            hashed_password = bcrypt.generate_password_hash(new_password).decode('utf-8')
            update_fields['password'] = hashed_password

        mongo.db.users.update_one({'_id': user_id}, {'$set': update_fields})

        # Refresh lại thông tin user trong session
        refreshed = mongo.db.users.find_one({'_id': user_id})
        if refreshed:
            login_user(User(refreshed))

        flash('Cập nhật thông tin cá nhân thành công.', 'success')
        return redirect(url_for('profile'))

    # GET
    return render_template('profile.html', user=user_doc)


@app.route('/user_management')
@login_required
@role_required(['admin', 'manager'])
def user_management():
    users = list(mongo.db.users.find())
    return render_template('user_management.html', users=users)


@app.route('/add_user', methods=['POST'])
@login_required
@role_required(['admin', 'manager'])
def add_user():
    username = request.form.get('username')
    password = request.form.get('password')
    email = request.form.get('email')
    fullName = request.form.get('fullName')
    role = request.form.get('role', 'user')
    status = request.form.get('status', 'active')

    if not username or not password:
        flash('Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu.', 'danger')
        return redirect(url_for('user_management'))

    # Manager không được tạo tài khoản có vai trò admin
    if current_user.role == 'manager' and role == 'admin':
        flash('Bạn không có quyền tạo tài khoản quản trị viên.', 'danger')
        return redirect(url_for('user_management'))

    if mongo.db.users.find_one({'username': username}):
        flash('Tên đăng nhập đã tồn tại.', 'danger')
        return redirect(url_for('user_management'))
    if email and mongo.db.users.find_one({'email': email}):
        flash('Email đã được sử dụng.', 'danger')
        return redirect(url_for('user_management'))

    hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')

    mongo.db.users.insert_one({
        'username': username,
        'password': hashed_password,
        'email': email,
        'fullName': fullName,
        'role': role,
        'status': status,
        'createdAt': datetime.utcnow()
    })

    flash('Đã thêm người dùng mới thành công.', 'success')
    return redirect(url_for('user_management'))


@app.route('/set_role/<user_id>', methods=['POST'])
@login_required
@role_required(['admin', 'manager'])
def set_role(user_id):
    new_role = request.form.get('role')
    target_user = mongo.db.users.find_one({'_id': ObjectId(user_id)})

    if not target_user:
        flash('Người dùng không tồn tại.', 'danger')
        return redirect(url_for('user_management'))

    # Admin can change any role, Manager can only change users to 'user' or 'manager'
    if current_user.role == 'admin':
        if new_role not in ['admin', 'manager', 'user']:
            flash('Vai trò không hợp lệ.', 'danger')
            return redirect(url_for('user_management'))
    elif current_user.role == 'manager':
        if new_role not in ['manager', 'user'] or target_user.get('role') == 'admin':
            flash('Bạn không có quyền thay đổi vai trò này.', 'danger')
            return redirect(url_for('user_management'))

    mongo.db.users.update_one({'_id': ObjectId(user_id)}, {'$set': {'role': new_role}})
    flash(f'Đã cập nhật vai trò cho người dùng {target_user.get("username")}.', 'success')
    return redirect(url_for('user_management'))


@app.route('/delete_user/<user_id>', methods=['POST'])
@login_required
@role_required(['admin', 'manager'])
def delete_user(user_id):
    target_user = mongo.db.users.find_one({'_id': ObjectId(user_id)})

    if not target_user:
        flash('Người dùng không tồn tại.', 'danger')
        return redirect(url_for('user_management'))

    # Prevent deleting self
    if str(target_user.get('_id')) == current_user.id:
        flash('Bạn không thể xóa chính mình.', 'danger')
        return redirect(url_for('user_management'))

    # Manager cannot delete an admin
    if current_user.role == 'manager' and target_user.get('role') == 'admin':
        flash('Bạn không có quyền xóa quản trị viên.', 'danger')
        return redirect(url_for('user_management'))

    mongo.db.users.delete_one({'_id': ObjectId(user_id)})
    flash(f'Đã xóa người dùng {target_user.get("username")}.', 'success')
    return redirect(url_for('user_management'))


@app.route('/edit_user/<user_id>', methods=['POST'])
@login_required
@role_required(['admin', 'manager'])
def edit_user(user_id):
    target_user = mongo.db.users.find_one({'_id': ObjectId(user_id)})

    if not target_user:
        flash('Người dùng không tồn tại.', 'danger')
        return redirect(url_for('user_management'))

    email = request.form.get('email') or None
    fullName = request.form.get('fullName') or None
    role = request.form.get('role') or target_user.get('role', 'user')
    status = request.form.get('status') or target_user.get('status', 'active')

    # Manager không được chỉnh sửa tài khoản admin
    if current_user.role == 'manager' and target_user.get('role') == 'admin':
        flash('Bạn không có quyền chỉnh sửa tài khoản quản trị viên.', 'danger')
        return redirect(url_for('user_management'))

    # Kiểm tra email trùng với tài khoản khác
    if email:
        existing_email = mongo.db.users.find_one({
            '_id': {'$ne': target_user['_id']},
            'email': email
        })
        if existing_email:
            flash('Email này đã được sử dụng bởi tài khoản khác.', 'danger')
            return redirect(url_for('user_management'))

    # Quy tắc chỉnh sửa vai trò
    if current_user.role == 'admin':
        if role not in ['admin', 'manager', 'user']:
            flash('Vai trò không hợp lệ.', 'danger')
            return redirect(url_for('user_management'))
    elif current_user.role == 'manager':
        # Manager chỉ được đổi role user/manager và không chạm vào admin
        if role not in ['manager', 'user'] or target_user.get('role') == 'admin':
            flash('Bạn không có quyền thay đổi vai trò này.', 'danger')
            return redirect(url_for('user_management'))

    update_fields = {
        'email': email,
        'fullName': fullName,
        'role': role,
        'status': status,
    }

    mongo.db.users.update_one({'_id': target_user['_id']}, {'$set': update_fields})
    flash(f'Đã cập nhật thông tin cho người dùng {target_user.get("username")}.', 'success')
    return redirect(url_for('user_management'))


@app.route('/history')
@login_required
def history():
    """Danh sách lịch sử nén ảnh.

    - User thường: chỉ xem lịch sử của chính mình.
    - Admin: xem lịch sử của tất cả người dùng.
    """
    page = int(request.args.get('page', 1))
    per_page = 10

    # Sử dụng collection "history" do bạn đã tạo sẵn
    coll = mongo.db.history
    query = {}

    # Bộ lọc chỉ dành cho admin
    user_filter = request.args.get('user', '').strip()
    start_date_str = request.args.get('start', '').strip()
    end_date_str = request.args.get('end', '').strip()

    if current_user.role != 'admin':
        # User thường: chỉ xem lịch sử của chính mình
        query['userId'] = ObjectId(current_user.id)
    else:
        # Admin có thể lọc theo username và khoảng ngày
        if user_filter:
            query['username'] = user_filter

        date_range = {}
        if start_date_str:
            try:
                start_dt = datetime.strptime(start_date_str, '%Y-%m-%d')
                date_range['$gte'] = start_dt
            except ValueError:
                pass
        if end_date_str:
            try:
                end_dt = datetime.strptime(end_date_str, '%Y-%m-%d')
                # Lấy đến cuối ngày
                end_dt = end_dt.replace(hour=23, minute=59, second=59, microsecond=999999)
                date_range['$lte'] = end_dt
            except ValueError:
                pass
        if date_range:
            query['timestamp'] = date_range

    total = coll.count_documents(query)
    skip = (page - 1) * per_page
    histories_cursor = (
        coll.find(query)
        .sort('timestamp', -1)
        .skip(skip)
        .limit(per_page)
    )
    histories = list(histories_cursor)

    return render_template(
        'history_mongo.html',
        histories=histories,
        page=page,
        per_page=per_page,
        total=total,
        user_filter=user_filter,
        start_date=start_date_str,
        end_date=end_date_str,
        user_options=sorted(coll.distinct('username')) if current_user.role == 'admin' else [],
    )


@app.route('/history_detail/<history_id>')
@login_required
def history_detail(history_id):
    """Trả về HTML chi tiết một bản ghi lịch sử (dùng cho modal)."""
    try:
        oid = ObjectId(history_id)
    except Exception:
        abort(404)

    doc = mongo.db.history.find_one({'_id': oid})
    if not doc:
        abort(404)

    if current_user.role != 'admin' and doc.get('userId') != ObjectId(current_user.id):
        abort(403)

    return render_template('history_detail.html', history=doc)


@app.route('/history/delete/<history_id>', methods=['POST'])
@login_required
def delete_history(history_id):
    """Xóa bản ghi lịch sử.

    - User: chỉ xóa được lịch sử của chính mình.
    - Admin: xóa được mọi bản ghi.
    """
    try:
        oid = ObjectId(history_id)
    except Exception:
        flash('Bản ghi không hợp lệ.', 'danger')
        return redirect(url_for('history'))

    coll = mongo.db.history
    doc = coll.find_one({'_id': oid})
    if not doc:
        flash('Bản ghi không tồn tại.', 'danger')
        return redirect(url_for('history'))

    if current_user.role != 'admin' and doc.get('userId') != ObjectId(current_user.id):
        flash('Bạn không có quyền xóa bản ghi này.', 'danger')
        return redirect(url_for('history'))

    coll.delete_one({'_id': oid})
    flash('Đã xóa bản ghi lịch sử nén ảnh.', 'success')
    return redirect(url_for('history'))


@app.route('/history/edit/<history_id>', methods=['GET', 'POST'])
@login_required
@role_required(['admin'])
def edit_history(history_id):
    """Chỉnh sửa một bản ghi lịch sử (chỉ admin)."""
    try:
        oid = ObjectId(history_id)
    except Exception:
        flash('Bản ghi không hợp lệ.', 'danger')
        return redirect(url_for('history'))

    coll = mongo.db.history
    doc = coll.find_one({'_id': oid})
    if not doc:
        flash('Bản ghi không tồn tại.', 'danger')
        return redirect(url_for('history'))

    if request.method == 'POST':
        compression_method = request.form.get('compressionMethod') or doc.get('compressionMethod')
        compression_type = request.form.get('compressionType') or doc.get('compressionType')
        try:
            compression_ratio = request.form.get('compressionRatio')
            compression_ratio = float(compression_ratio) if compression_ratio else doc.get('compressionRatio')
        except ValueError:
            compression_ratio = doc.get('compressionRatio')

        update_fields = {
            'compressionMethod': compression_method,
            'compressionType': compression_type,
            'compressionRatio': compression_ratio,
        }

        coll.update_one({'_id': oid}, {'$set': update_fields})
        flash('Đã cập nhật bản ghi lịch sử nén.', 'success')
        return redirect(url_for('history'))

    return render_template('history_edit.html', history=doc)

def allowed(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in {'png', 'jpg', 'jpeg', 'tif', 'tiff'}

@app.route('/compress', methods=['POST'])
@login_required
def compress():
    f = request.files.get('file')
    method = request.form.get('method', 'jpeg')
    quality = int(request.form.get('quality', 75))
    if not f:
        return jsonify({'error': 'No file uploaded'}), 400

    # Tên gốc do người dùng upload (giữ lại để hiển thị, không dùng để lưu file trực tiếp)
    original_filename = os.path.basename(f.filename) if f.filename else ''
    filename = secure_filename(original_filename)  # tên an toàn dùng cho lưu file

    if not filename or not allowed(filename):
        return jsonify({'error': 'File type not allowed'}), 400

    orig_name = f'{current_user.id}_{int(datetime.utcnow().timestamp())}_{filename}'
    orig_path = os.path.join(app.config['UPLOAD_FOLDER'], orig_name)
    f.save(orig_path)
    orig_size = os.path.getsize(orig_path)

    img = Image.open(orig_path)
    used_quality, out_name, out_path, out_size = None, None, None, None
    rgb_img = img.convert('RGB')

    if method == 'lzw':
        out_name = os.path.splitext(orig_name)[0] + '.gif'
        out_path = os.path.join(app.config['UPLOAD_FOLDER'], out_name)
        rgb_img.save(out_path, format='GIF')
        out_size = os.path.getsize(out_path)
    elif method == 'webp':
        out_name = os.path.splitext(orig_name)[0] + '.webp'
        out_path = os.path.join(app.config['UPLOAD_FOLDER'], out_name)
        rgb_img.save(out_path, format='WEBP', quality=quality)
        used_quality, out_size = quality, os.path.getsize(out_path)
    elif method == 'rlc':
        # Dùng ảnh xám để mô phỏng kích thước nén, nhưng ảnh hiển thị vẫn giữ màu
        g_img = img.convert('L')
        pixels = list(g_img.getdata())
        encoded = bytearray()
        if pixels:
            prev, run = pixels[0], 1
            for p in pixels[1:]:
                if p == prev and run < 255: run += 1
                else:
                    encoded.extend([run, prev])
                    prev, run = p, 1
            encoded.extend([run, prev])
        # Kích thước nén lý thuyết theo RLC (tính bằng byte)
        out_size = len(encoded)
        # Ảnh hiển thị sau nén giữ nguyên màu (PNG)
        out_name = os.path.splitext(orig_name)[0] + '_rlc.png'
        out_path = os.path.join(app.config['UPLOAD_FOLDER'], out_name)
        rgb_img.save(out_path, format='PNG')
    elif method == 'huffman':
        # Dùng ảnh xám để tính toán Huffman, nhưng ảnh hiển thị vẫn giữ màu
        g_img = img.convert('L')
        pixels = list(g_img.getdata())
        # Kích thước nén lý thuyết theo Huffman (tính bằng byte)
        out_size = _huffman_encode_pixels(pixels)
        # Ảnh hiển thị sau nén giữ nguyên màu (PNG)
        out_name = os.path.splitext(orig_name)[0] + '_huff.png'
        out_path = os.path.join(app.config['UPLOAD_FOLDER'], out_name)
        rgb_img.save(out_path, format='PNG')
    elif method == 'quant':  # Phương pháp Lượng tử hóa véc-tơ (Vector Quantization - VQ)
        # Chọn kích thước khối cố định 4x4 như ví dụ trong lý thuyết
        block_size = 4

        # Làm việc trên kênh độ sáng Y trong không gian YCbCr để giữ màu
        ycbcr_img = img.convert('YCbCr')
        y_channel, cb_channel, cr_channel = ycbcr_img.split()

        blocks, new_w, new_h = _image_to_blocks(y_channel, block_size)

        if not blocks:
            # Nếu ảnh quá nhỏ, fallback: lưu PNG màu không nén mô phỏng
            out_name = os.path.splitext(orig_name)[0] + '_vq.png'
            out_path = os.path.join(app.config['UPLOAD_FOLDER'], out_name)
            rgb_img.save(out_path, format='PNG')
            out_size = os.path.getsize(out_path)
            used_quality = None
        else:
            # Mapping Quality (10-95) -> kích thước bảng mã (codebook size)
            # Dùng các mức 16, 32, 64, 128, 256 từ mã (power-of-two)
            q = max(10, min(95, quality))
            norm = (q - 10) / 85.0  # 0..1
            exp = 4 + norm * 4      # 4..8
            codebook_size = 2 ** int(round(exp))  # 16..256

            codebook = _lbg_codebook(blocks, codebook_size)
            if not codebook:
                # Fallback nếu huấn luyện thất bại
                out_name = os.path.splitext(orig_name)[0] + '_vq.png'
                out_path = os.path.join(app.config['UPLOAD_FOLDER'], out_name)
                g_img.save(out_path, format='PNG')
                out_size = os.path.getsize(out_path)
                used_quality = None
            else:
                # Mã hóa: với mỗi khối, tìm từ mã gần nhất
                recon_blocks = []
                indices = []
                for v in blocks:
                    best_i = 0
                    best_d = None
                    for i, c in enumerate(codebook):
                        d = _euclidean_distance2(v, c)
                        if best_d is None or d < best_d:
                            best_d = d
                            best_i = i
                    indices.append(best_i)
                    recon_blocks.append(codebook[best_i])

                # Tạo lại kênh Y từ các khối đã lượng tử hóa
                recon_y = _blocks_to_image(recon_blocks, new_w, new_h, block_size)

                # Tính dung lượng nén lý thuyết:
                # - Mỗi khối lưu chỉ số index: log2(K) bit
                # - Bảng mã: K * (block_size^2) * 8 bit
                K = max(1, len(codebook))
                num_blocks = len(blocks)
                dim = block_size * block_size
                bits_per_index = 1 if K <= 1 else int(math.ceil(math.log2(K)))
                bits_index = num_blocks * bits_per_index
                bits_codebook = K * dim * 8
                out_size = int((bits_index + bits_codebook + 7) // 8)  # làm tròn lên byte

                # Lưu ảnh tái tạo để hiển thị (giữ màu bằng cách ghép lại Y với Cb,Cr gốc)
                out_name = os.path.splitext(orig_name)[0] + '_vq.png'
                out_path = os.path.join(app.config['UPLOAD_FOLDER'], out_name)
                if recon_y is not None:
                    cb_crop = cb_channel.crop((0, 0, new_w, new_h))
                    cr_crop = cr_channel.crop((0, 0, new_w, new_h))
                    recon_ycbcr = Image.merge('YCbCr', (recon_y, cb_crop, cr_crop))
                    recon_rgb = recon_ycbcr.convert('RGB')
                    recon_rgb.save(out_path, format='PNG')
                used_quality = quality
    else:  # Fallback JPEG (ít dùng)
        out_name = os.path.splitext(orig_name)[0] + '.jpg'
        out_path = os.path.join(app.config['UPLOAD_FOLDER'], out_name)
        rgb_img.save(out_path, format='JPEG', quality=quality)
        used_quality, out_size = quality, os.path.getsize(out_path)

    ratio = round(orig_size / out_size, 2) if out_size and out_size > 0 else None
    # Ghi lịch sử nén ảnh vào MongoDB
    try:
        method_display = {
            'jpeg': 'JPEG',  # để tương thích dữ liệu cũ nếu có
            'webp': 'WebP',
            'lzw': 'LZW',
            'rlc': 'RLC',
            'huffman': 'Huffman',
            'quant': 'Lượng tử hóa véc-tơ (VQ)'
        }.get(method, method.upper())

        compression_type = 'lossy' if method in ['jpeg', 'webp', 'quant'] else 'lossless'

        # Dựa trên tên file gốc người dùng upload để dễ hiểu hơn
        # - Tên lưu trong lịch sử: "<tên_gốc>_nen.<ext>"
        # - Tên khi tải về:       "<tên gốc> nén.<ext>"
        base_name, orig_ext = os.path.splitext(original_filename or filename)
        _, out_ext = os.path.splitext(out_name) if out_name else (None, orig_ext)
        history_file_name = f"{base_name}_nen{out_ext or orig_ext}"
        download_file_name = f"{base_name} nén{out_ext or orig_ext}"

        history_doc = {
            'userId': ObjectId(current_user.id),
            'username': current_user.username,
            'originalImage': {
                'fileName': original_filename or filename,
                'filePath': f"/static/uploads/{orig_name}",
                'fileSize': orig_size,
            },
            'compressedImage': {
                'fileName': history_file_name,
                'filePath': f"/static/uploads/{out_name}" if out_name else None,
                'fileSize': out_size,
            },
            'compressionMethod': method_display,
            'compressionType': compression_type,
            'compressionRatio': ratio,
            'quality': used_quality,
            'timestamp': datetime.utcnow(),
        }

        # Collection lưu lịch sử nén: "history"
        mongo.db.history.insert_one(history_doc)
    except Exception as e:
        # Không làm hỏng luồng nén nếu việc ghi lịch sử thất bại
        print('WARNING: cannot write compression history:', e)

    return jsonify({
        'orig_url': url_for('static', filename=f'uploads/{orig_name}'),
        'out_url': url_for('static', filename=f'uploads/{out_name}') if out_name else None,
        'orig_size': orig_size,
        'out_size': out_size,
        'ratio': ratio,
        'quality': used_quality,
        'download_name': download_file_name,
    })

if __name__ == '__main__':
    # Before starting, verify MongoDB connection and create admin if needed
    with app.app_context():
        try:
            # attempt a lightweight command to ensure the client can talk to server
            mongo.cx.admin.command('ping')
        except Exception as e:
            print('ERROR: Cannot connect to MongoDB:', e)
            print('Please check your MONGO_URI and network connectivity. Exiting.')
            raise SystemExit(1)

        try:
            # create default admin if not exists
            # ensure mongo.db is available before accessing collections
            if getattr(mongo, 'db', None) is None:
                print('WARNING: mongo.db is not available; skipping admin creation.')
            else:
                users_coll = mongo.db.users
                if users_coll.count_documents({'username': 'admin'}) == 0:
                    hashed_password = bcrypt.generate_password_hash('admin').decode('utf-8')
                    users_coll.insert_one({
                        'username': 'admin',
                        'password': hashed_password,
                        'role': 'admin',
                        'email': 'admin@example.com',
                        'fullName': 'Administrator',
                        'status': 'active',
                    })
                    print("Admin user created with username 'admin' and password 'admin'.")
        except Exception as e:
            print('WARNING: Could not ensure admin user exists:', e)

    app.run(debug=False)
