from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, send_from_directory, abort
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, login_user, logout_user, login_required, current_user, UserMixin
from flask_wtf.csrf import CSRFProtect
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
from sqlalchemy.orm import joinedload
from sqlalchemy.exc import IntegrityError
from functools import wraps
from PIL import Image
import barcode
from barcode.writer import ImageWriter
import os
import uuid
from datetime import datetime

# ================== تحميل الإعدادات ==================

load_dotenv()

app = Flask(__name__)

app.config['SECRET_KEY'] = os.getenv('SECRET_KEY')
app.config['SQLALCHEMY_DATABASE_URI'] = os.getenv('DATABASE_URL')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['MAX_CONTENT_LENGTH'] = int(os.getenv('MAX_UPLOAD_SIZE', 4 * 1024 * 1024))

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

UPLOAD_FOLDER = os.path.join(BASE_DIR, 'static', 'uploads', 'products')
BARCODE_FOLDER = os.path.join(BASE_DIR, 'static', 'barcodes')

os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(BARCODE_FOLDER, exist_ok=True)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['BARCODE_FOLDER'] = BARCODE_FOLDER

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp'}

# ================== Extensions ==================

csrf = CSRFProtect(app)

db = SQLAlchemy(app)

login_manager = LoginManager(app)
login_manager.login_view = 'login'

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=["300 per day", "50 per hour"]
)

# ================== Helpers ==================

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not current_user.is_admin:
            abort(403)
        return f(*args, **kwargs)
    return decorated


def save_image(file):
    if not allowed_file(file.filename):
        raise ValueError('صيغة الصورة غير مدعومة')

    unique_name = f"{uuid.uuid4()}_{secure_filename(file.filename)}"
    path = os.path.join(app.config['UPLOAD_FOLDER'], unique_name)

    image = Image.open(file)
    image.verify()

    file.seek(0)
    image = Image.open(file)
    image.thumbnail((1200, 1200))
    image.save(path)

    return unique_name


def generate_barcode_image(code):
    barcode_class = barcode.get_barcode_class('code128')

    filename = f"barcode_{code}"
    full_path = os.path.join(app.config['BARCODE_FOLDER'], filename)

    generated = barcode_class(code, writer=ImageWriter())
    generated.save(full_path)

    return f"{filename}.png"

# ================== Models ==================

class Branch(db.Model):
    __tablename__ = 'branches'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    address = db.Column(db.Text)
    phone = db.Column(db.String(20))
    is_active = db.Column(db.Boolean, default=True)


class User(UserMixin, db.Model):
    __tablename__ = 'users'

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    is_admin = db.Column(db.Boolean, default=False)
    is_active = db.Column(db.Boolean, default=True)

    branch_id = db.Column(db.Integer, db.ForeignKey('branches.id'))
    branch = db.relationship('Branch', backref='users')


class Category(db.Model):
    __tablename__ = 'categories'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)


class Product(db.Model):
    __tablename__ = 'products'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)

    price = db.Column(db.Float, nullable=False, default=0)

    sku = db.Column(db.String(100), unique=True, nullable=False)
    barcode = db.Column(db.String(100), unique=True)
    barcode_image = db.Column(db.String(200))

    quantity = db.Column(db.Integer, default=0)
    min_stock = db.Column(db.Integer, default=5)

    image_filename = db.Column(db.String(200))

    is_active = db.Column(db.Boolean, default=True)

    category_id = db.Column(db.Integer, db.ForeignKey('categories.id'), nullable=False)
    category = db.relationship('Category', backref='products')


class Sale(db.Model):
    __tablename__ = 'sales'

    id = db.Column(db.Integer, primary_key=True)

    invoice_number = db.Column(db.String(50), unique=True, nullable=False)

    total_amount = db.Column(db.Float, nullable=False)
    discount = db.Column(db.Float, default=0)
    final_amount = db.Column(db.Float, nullable=False)

    payment_method = db.Column(db.String(50), default='cash')

    customer_email = db.Column(db.String(120))

    seller_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    branch_id = db.Column(db.Integer, db.ForeignKey('branches.id'))

    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    seller = db.relationship('User', backref='sales')
    branch = db.relationship('Branch', backref='sales')


class SaleItem(db.Model):
    __tablename__ = 'sale_items'

    id = db.Column(db.Integer, primary_key=True)

    quantity = db.Column(db.Integer, nullable=False)
    unit_price = db.Column(db.Float, nullable=False)
    total_price = db.Column(db.Float, nullable=False)

    sale_id = db.Column(db.Integer, db.ForeignKey('sales.id'))
    product_id = db.Column(db.Integer, db.ForeignKey('products.id'))

    product = db.relationship('Product')

# ================== Login Loader ==================

@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))

# ================== Routes ==================

@app.route('/')
@login_required
def index():

    stats = {
        'products_count': Product.query.count(),
        'sales_count': Sale.query.count(),
        'categories_count': Category.query.count(),
        'low_stock': Product.query.filter(Product.quantity <= Product.min_stock).all()
    }

    return render_template('index.html', stats=stats)

# ================== Login ==================

@app.route('/login', methods=['GET', 'POST'])
@limiter.limit('5 per minute')
def login():

    if request.method == 'POST':

        username = request.form.get('username')
        password = request.form.get('password')

        user = User.query.filter_by(username=username).first()

        if user and user.is_active and check_password_hash(user.password_hash, password):
            login_user(user)
            return redirect(url_for('index'))

        flash('بيانات الدخول غير صحيحة', 'danger')

    return render_template('login.html')

# ================== Logout ==================

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# ================== Products ==================

@app.route('/products')
@login_required
def products_list():

    category_id = request.args.get('category_id', type=int)

    query = Product.query.options(joinedload(Product.category))

    if category_id:
        query = query.filter_by(category_id=category_id)

    products = query.all()

    return render_template(
        'products.html',
        products=products,
        categories=Category.query.all(),
        selected_category=category_id
    )

# ================== Add Product ==================

@app.route('/products/add', methods=['POST'])
@login_required
@admin_required
def add_product():

    try:

        sku = request.form['sku'].strip()

        existing = Product.query.filter_by(sku=sku).first()

        if existing:
            flash('SKU مستخدم بالفعل', 'danger')
            return redirect('/products')

        image_name = None

        if 'image' in request.files and request.files['image'].filename:
            image_name = save_image(request.files['image'])

        barcode_value = request.form.get('barcode')

        if not barcode_value:
            barcode_value = f"SKU-{uuid.uuid4().hex[:8].upper()}"

        barcode_image = generate_barcode_image(barcode_value)

        product = Product(
            name=request.form['name'],
            description=request.form.get('description'),
            price=float(request.form['price']),
            sku=sku,
            barcode=barcode_value,
            barcode_image=barcode_image,
            quantity=int(request.form.get('quantity', 0)),
            min_stock=int(request.form.get('min_stock', 5)),
            image_filename=image_name,
            category_id=int(request.form['category_id']),
            is_active='is_active' in request.form
        )

        db.session.add(product)
        db.session.commit()

        flash('تم إضافة المنتج بنجاح', 'success')

    except IntegrityError:
        db.session.rollback()
        flash('البيانات مكررة', 'danger')

    except Exception as e:
        db.session.rollback()
        flash(str(e), 'danger')

    return redirect('/products')

# ================== Barcode Image Route ==================

@app.route('/barcode/<filename>')
def barcode_file(filename):
    return send_from_directory(app.config['BARCODE_FOLDER'], filename)

# ================== POS ==================

@app.route('/api/pos/sell', methods=['POST'])
@login_required
def process_sale():

    try:

        data = request.get_json()

        items = data.get('items', [])

        if not items:
            return jsonify({'error': 'العربة فارغة'}), 400

        invoice = f"INV-{datetime.now().strftime('%Y%m%d%H%M%S')}"

        total = 0

        products_map = {}

        for item in items:

            product = db.session.get(Product, item['product_id'])

            if not product:
                return jsonify({'error': 'منتج غير موجود'}), 404

            if product.quantity < item['quantity']:
                return jsonify({'error': f'{product.name} غير متوفر'}), 400

            total += product.price * item['quantity']

            products_map[product.id] = product

        discount = float(data.get('discount', 0))

        if discount < 0 or discount > total:
            return jsonify({'error': 'الخصم غير صالح'}), 400

        final_amount = total - discount

        sale = Sale(
            invoice_number=invoice,
            total_amount=total,
            discount=discount,
            final_amount=final_amount,
            payment_method=data.get('payment_method', 'cash'),
            customer_email=data.get('customer_email'),
            seller_id=current_user.id,
            branch_id=current_user.branch_id
        )

        db.session.add(sale)
        db.session.flush()

        for item in items:

            product = products_map[item['product_id']]

            product.quantity -= item['quantity']

            sale_item = SaleItem(
                sale_id=sale.id,
                product_id=product.id,
                quantity=item['quantity'],
                unit_price=product.price,
                total_price=product.price * item['quantity']
            )

            db.session.add(sale_item)

        db.session.commit()

        return jsonify({
            'success': True,
            'invoice': invoice,
            'final_amount': final_amount
        })

    except Exception as e:
        db.session.rollback()

        return jsonify({
            'error': str(e)
        }), 500

# ================== Sales ==================

@app.route('/sales')
@login_required
def sales_list():

    sales = Sale.query.options(
        joinedload(Sale.seller),
        joinedload(Sale.branch)
    ).order_by(Sale.created_at.desc()).all()

    total_money = sum(s.final_amount for s in sales)

    return render_template(
        'sales.html',
        sales=sales,
        total_money=total_money
    )

# ================== Init DB ==================

def create_default_data():

    if not User.query.filter_by(username='admin').first():

        branch = Branch(
            name='الفرع الرئيسي'
        )

        db.session.add(branch)
        db.session.commit()

        admin = User(
            username='admin',
            email='admin@store.com',
            password_hash=generate_password_hash('admin123'),
            is_admin=True,
            branch_id=branch.id
        )

        db.session.add(admin)
        db.session.commit()

# ================== Main ==================

if __name__ == '__main__':

    with app.app_context():
        db.create_all()
        create_default_data()

    app.run(host='0.0.0.0', port=5000)
```

---

# كيفية عرض صورة الباركود داخل HTML

```html
<img src="{{ url_for('barcode_file', filename=product.barcode_image) }}">
```