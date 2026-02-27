from flask import Flask, render_template, request, redirect, url_for, session
from pymongo import MongoClient
from werkzeug.utils import secure_filename
import os, time
from bson import ObjectId
from datetime import timedelta
import pymongo

app = Flask(__name__)
app.secret_key = 'your-secret-key-here-change-this-in-production'
app.permanent_session_lifetime = timedelta(days=1)

app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

try:
    client = MongoClient('mongodb://localhost:27017/', serverSelectionTimeoutMS=5000)
    client.admin.command('ping')
    db = client['ecommerce_db']
    products_collection = db['products']
    gallery_collection   = db['gallery']
    dealers_collection   = db['dealers']
    stock_collection     = db['stock']
    products_collection.create_index([('name', pymongo.ASCENDING)])
    print("✓ Connected to MongoDB successfully!")
except Exception as e:
    print(f"✗ Error connecting to MongoDB: {e}")
    exit(1)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def login_required(f):
    def decorated_function(*args, **kwargs):
        if not session.get('logged_in'):
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    decorated_function.__name__ = f.__name__
    return decorated_function

def save_file(file):
    """Save uploaded file and return filename."""
    if file and allowed_file(file.filename):
        filename = f"{int(time.time())}_{secure_filename(file.filename)}"
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
        return filename
    return None

# ===== PUBLIC ROUTES =====

@app.route('/')
def index():
    try:
        products = list(products_collection.find().limit(6))
        gallery  = list(gallery_collection.find())
        dealers  = list(dealers_collection.find())
        stock    = list(stock_collection.find())
        return render_template('index.html', products=products, gallery=gallery, dealers=dealers, stock=stock)
    except Exception as e:
        print(f"Error in index route: {e}")
        return render_template('index.html', products=[], gallery=[], dealers=[], stock=[])

@app.route('/products')
def products():
    try:
        all_products = list(products_collection.find())
        return render_template('products.html', products=all_products)
    except Exception as e:
        return render_template('products.html', products=[])

@app.route('/product/<id>')
def single_product(id):
    try:
        product = products_collection.find_one({'_id': ObjectId(id)})
        if product:
            return render_template('single_product.html', product=product)
        return "Product not found", 404
    except Exception as e:
        return "Product not found", 404

@app.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('logged_in'):
        return redirect(url_for('dashboard'))
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        if username == 'admin' and password == 'admin123':
            session.permanent = True
            session['logged_in'] = True
            session['username'] = username
            next_page = request.args.get('next')
            return redirect(next_page or url_for('dashboard'))
        return render_template('login.html', error="Invalid credentials")
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

# ===== ADMIN DASHBOARD =====

@app.route('/dashboard')
@login_required
def dashboard():
    try:
        products = list(products_collection.find())
        gallery  = list(gallery_collection.find())
        dealers  = list(dealers_collection.find())
        stock    = list(stock_collection.find())
        return render_template('dashboard.html',
                               products=products, gallery=gallery,
                               dealers=dealers, stock=stock)
    except Exception as e:
        print(f"Error in dashboard: {e}")
        return render_template('dashboard.html', products=[], gallery=[], dealers=[], stock=[])

# ===== PRODUCT ROUTES =====

@app.route('/admin/add-product', methods=['POST'])
@login_required
def add_product():
    name     = request.form.get('name')
    subtitle = request.form.get('subtitle', '')
    price    = request.form.get('price', 0)
    image    = request.files.get('image')
    filename = save_file(image)
    if not filename:
        return "Invalid or missing image file", 400
    products_collection.insert_one({
        'name': name, 'subtitle': subtitle,
        'price': float(price), 'image': filename
    })
    return redirect(url_for('dashboard'))

@app.route('/admin/edit-product/<id>', methods=['POST'])
@login_required
def edit_product(id):
    name     = request.form.get('name')
    subtitle = request.form.get('subtitle', '')
    price    = request.form.get('price', 0)
    image    = request.files.get('image')
    update = {'name': name, 'subtitle': subtitle, 'price': float(price)}
    filename = save_file(image)
    if filename:
        update['image'] = filename
    products_collection.update_one({'_id': ObjectId(id)}, {'$set': update})
    return redirect(url_for('dashboard'))

@app.route('/admin/delete-product/<id>')
@login_required
def delete_product(id):
    product = products_collection.find_one({'_id': ObjectId(id)})
    if product and product.get('image'):
        img_path = os.path.join(app.config['UPLOAD_FOLDER'], product['image'])
        if os.path.exists(img_path):
            os.remove(img_path)
    products_collection.delete_one({'_id': ObjectId(id)})
    return redirect(url_for('dashboard'))

# ===== GALLERY ROUTES =====

@app.route('/admin/add-gallery', methods=['POST'])
@login_required
def add_gallery():
    image   = request.files.get('image')
    caption = request.form.get('caption', '')
    filename = save_file(image)
    if not filename:
        return "Invalid or missing image file", 400
    gallery_collection.insert_one({'image': filename, 'caption': caption})
    return redirect(url_for('dashboard'))

@app.route('/admin/delete-gallery/<id>')
@login_required
def delete_gallery(id):
    item = gallery_collection.find_one({'_id': ObjectId(id)})
    if item and item.get('image'):
        img_path = os.path.join(app.config['UPLOAD_FOLDER'], item['image'])
        if os.path.exists(img_path):
            os.remove(img_path)
    gallery_collection.delete_one({'_id': ObjectId(id)})
    return redirect(url_for('dashboard'))

# ===== DEALER ROUTES =====

@app.route('/admin/add-dealer', methods=['POST'])
@login_required
def add_dealer():
    dealers_collection.insert_one({
        'name':     request.form.get('name'),
        'location': request.form.get('location', ''),
        'contact':  request.form.get('contact', '')
    })
    return redirect(url_for('dashboard'))

@app.route('/admin/delete-dealer/<id>')
@login_required
def delete_dealer(id):
    dealers_collection.delete_one({'_id': ObjectId(id)})
    return redirect(url_for('dashboard'))

# ===== STOCK ROUTES =====

@app.route('/admin/add-stock', methods=['POST'])
@login_required
def add_stock():
    stock_collection.insert_one({
        'item':        request.form.get('item'),
        'quantity_kg': request.form.get('quantity_kg', ''),
        'status':      request.form.get('status', 'Available')
    })
    return redirect(url_for('dashboard'))

@app.route('/admin/delete-stock/<id>')
@login_required
def delete_stock(id):
    stock_collection.delete_one({'_id': ObjectId(id)})
    return redirect(url_for('dashboard'))

# ===== RUN =====

if __name__ == '__main__':
    app.run(debug=True, host='127.0.0.1', port=5000)