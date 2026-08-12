from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3, os
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
from datetime import date

app = Flask(__name__)
app.secret_key = "beanora-cafe-demo-secret"
DB = os.path.join(os.path.dirname(__file__), "cafe.db")

MENU = [
("Cappuccino","Coffee","Rich espresso with steamed milk foam",120,"/static/images/cappuccino.svg"),
("Cold Coffee with Ice Cream","Coffee","Blended cold coffee topped with vanilla ice cream",150,"https://images.unsplash.com/photo-1517701604599-bb29b565090c?w=500"),
("Masala Chai","Tea","Traditional Indian spiced milk tea",50,"https://images.unsplash.com/photo-1576092768241-dec231879fc3?w=500"),
("Classic Cheese Burger","Burgers","Crispy patty with cheese and fresh vegetables",180,"https://images.unsplash.com/photo-1568901346375-23c9450c58cd?w=500"),
("Margherita Pizza","Pizza","Classic mozzarella cheese with basil topping",290,"https://images.unsplash.com/photo-1604382354936-07c5d9983bd3?w=500"),
("French Fries","Snacks","Crispy golden salted potato fries",110,"https://images.unsplash.com/photo-1573080496219-bb080dd4f877?w=500"),
("Chocolate Brownie","Desserts","Chocolate brownie with fudge sauce",160,"https://images.unsplash.com/photo-1606313564200-e75d5e30476c?w=500"),
("Fresh Lime Soda","Drinks","Refreshing fizzy lemon soda",80,"https://images.unsplash.com/photo-1513558161293-cdaf765ed2fd?w=500")
]

def db():
    con=sqlite3.connect(DB)
    con.row_factory=sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    return con

def init_db():
    con=db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,email TEXT UNIQUE NOT NULL,mobile TEXT NOT NULL,password TEXT NOT NULL,role TEXT DEFAULT 'customer',created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS menu_items(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT NOT NULL,category TEXT NOT NULL,description TEXT NOT NULL,price REAL NOT NULL,image TEXT DEFAULT '',is_available INTEGER DEFAULT 1,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL,order_type TEXT NOT NULL,table_number TEXT,address TEXT,subtotal REAL NOT NULL,tax REAL NOT NULL,total_amount REAL NOT NULL,payment_method TEXT NOT NULL,payment_status TEXT DEFAULT 'Paid',order_status TEXT DEFAULT 'Placed',created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE);
    CREATE TABLE IF NOT EXISTS order_items(id INTEGER PRIMARY KEY AUTOINCREMENT,order_id INTEGER NOT NULL,item_id INTEGER NOT NULL,item_name TEXT NOT NULL,price REAL NOT NULL,quantity INTEGER NOT NULL,FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE);
    CREATE TABLE IF NOT EXISTS reservations(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL,res_date TEXT NOT NULL,res_time TEXT NOT NULL,guests INTEGER NOT NULL,status TEXT DEFAULT 'Pending',created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE);
    CREATE TABLE IF NOT EXISTS reviews(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL,order_id INTEGER NOT NULL,rating INTEGER NOT NULL,comment TEXT NOT NULL,created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,FOREIGN KEY(order_id) REFERENCES orders(id) ON DELETE CASCADE);
    """)
    if con.execute("SELECT COUNT(*) FROM users").fetchone()[0]==0:
        con.execute("INSERT INTO users(name,email,mobile,password,role) VALUES(?,?,?,?,?)",
                    ("Admin Owner","admin@cafe.com","9876543210",generate_password_hash("admin123"),"admin"))
    if con.execute("SELECT COUNT(*) FROM menu_items").fetchone()[0]==0:
        con.executemany("INSERT INTO menu_items(name,category,description,price,image) VALUES(?,?,?,?,?)", MENU)
    # Keep the Cappuccino image local so it works even when external image URLs fail.
    con.execute("UPDATE menu_items SET image=? WHERE name=?", ("/static/images/cappuccino.svg", "Cappuccino"))
    con.commit(); con.close()

def login_required(f):
    @wraps(f)
    def w(*a,**kw):
        if "user_id" not in session:
            flash("Please login first.","error"); return redirect(url_for("login"))
        return f(*a,**kw)
    return w

def admin_required(f):
    @wraps(f)
    def w(*a,**kw):
        if session.get("role")!="admin":
            flash("Admin access required.","error"); return redirect(url_for("login"))
        return f(*a,**kw)
    return w

@app.context_processor
def globals():
    return {"cart_count":sum(session.get("cart",{}).values())}

@app.route("/")
def index():
    con=db()
    popular=con.execute("SELECT * FROM menu_items WHERE is_available=1 LIMIT 3").fetchall()
    reviews=con.execute("SELECT r.*,u.name FROM reviews r JOIN users u ON r.user_id=u.id ORDER BY r.id DESC LIMIT 3").fetchall()
    con.close()
    return render_template("index.html",popular=popular,reviews=reviews)

@app.route("/menu",methods=["GET","POST"])
def menu():
    if request.method=="POST":
        item_id=int(request.form["item_id"])
        cart=session.setdefault("cart",{})
        key=str(item_id); cart[key]=cart.get(key,0)+1
        session.modified=True; flash("Item added to cart.","success")
        return redirect(url_for("menu"))
    con=db(); items=con.execute("SELECT * FROM menu_items ORDER BY id DESC").fetchall(); con.close()
    return render_template("menu.html",items=items,categories=["Coffee","Tea","Snacks","Burgers","Pizza","Desserts","Drinks"])

@app.route("/cart")
def cart():
    cart=session.get("cart",{})
    items=[]; subtotal=0
    if cart:
        con=db()
        for iid,q in cart.items():
            item=con.execute("SELECT * FROM menu_items WHERE id=?",(int(iid),)).fetchone()
            if item:
                sub=item["price"]*q; subtotal+=sub
                items.append({"item":item,"qty":q,"sub":sub})
        con.close()
    return render_template("cart.html",items=items,subtotal=subtotal,tax=subtotal*.05,total=subtotal*1.05)

@app.route("/cart/<action>/<int:item_id>")
def cart_action(action,item_id):
    cart=session.setdefault("cart",{}); key=str(item_id)
    if action=="increase": cart[key]=cart.get(key,0)+1
    elif action=="decrease" and key in cart:
        cart[key]-=1
        if cart[key]<=0: del cart[key]
    elif action=="remove": cart.pop(key,None)
    session.modified=True
    return redirect(url_for("cart"))

@app.route("/cart/clear")
def clear_cart():
    session.pop("cart",None); return redirect(url_for("cart"))

@app.route("/register",methods=["GET","POST"])
def register():
    if request.method=="POST":
        name=request.form["name"].strip(); email=request.form["email"].strip(); mobile=request.form["mobile"].strip()
        password=request.form["password"]; confirm=request.form["confirm_password"]
        if password!=confirm: flash("Passwords do not match!","error")
        else:
            try:
                con=db(); con.execute("INSERT INTO users(name,email,mobile,password) VALUES(?,?,?,?)",(name,email,mobile,generate_password_hash(password))); con.commit(); con.close()
                flash("Registration successful! Please login.","success"); return redirect(url_for("login"))
            except sqlite3.IntegrityError: flash("Email is already registered!","error")
    return render_template("register.html")

@app.route("/login",methods=["GET","POST"])
def login():
    if request.method=="POST":
        con=db(); user=con.execute("SELECT * FROM users WHERE email=?",(request.form["email"].strip(),)).fetchone(); con.close()
        if user and check_password_hash(user["password"],request.form["password"]):
            session.update(user_id=user["id"],user_name=user["name"],role=user["role"])
            return redirect(url_for("admin_dashboard" if user["role"]=="admin" else "index"))
        flash("Invalid email or password.","error")
    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear(); return redirect(url_for("index"))

@app.route("/checkout",methods=["GET","POST"])
@login_required
def checkout():
    if not session.get("cart"): return redirect(url_for("menu"))
    con=db(); cart=session["cart"]; rows=[]; subtotal=0
    for iid,q in cart.items():
        item=con.execute("SELECT * FROM menu_items WHERE id=? AND is_available=1",(int(iid),)).fetchone()
        if item:
            rows.append((item,q)); subtotal+=item["price"]*q
    if request.method=="POST":
        typ=request.form["order_type"]; table=request.form.get("table_number","").strip() if typ=="Dine-In" else None
        address=request.form.get("address","").strip() if typ=="Delivery" else None
        tax=subtotal*.05; total=subtotal+tax
        cur=con.execute("""INSERT INTO orders(user_id,order_type,table_number,address,subtotal,tax,total_amount,payment_method)
                           VALUES(?,?,?,?,?,?,?,?)""",(session["user_id"],typ,table,address,subtotal,tax,total,request.form["payment_method"]))
        oid=cur.lastrowid
        for item,q in rows:
            con.execute("INSERT INTO order_items(order_id,item_id,item_name,price,quantity) VALUES(?,?,?,?,?)",(oid,item["id"],item["name"],item["price"],q))
        con.commit(); con.close(); session.pop("cart",None)
        flash("Order placed successfully!","success"); return redirect(url_for("orders"))
    con.close(); return render_template("checkout.html",items=rows,subtotal=subtotal,tax=subtotal*.05,total=subtotal*1.05)

@app.route("/orders")
@login_required
def orders():
    con=db(); rows=con.execute("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC",(session["user_id"],)).fetchall(); con.close()
    return render_template("orders.html",orders=rows)

@app.route("/reservation",methods=["GET","POST"])
@login_required
def reservation():
    if request.method=="POST":
        con=db(); con.execute("INSERT INTO reservations(user_id,res_date,res_time,guests) VALUES(?,?,?,?)",
                              (session["user_id"],request.form["res_date"],request.form["res_time"],request.form["guests"]))
        con.commit(); con.close(); flash("Table reservation requested successfully!","success")
    con=db(); rows=con.execute("SELECT * FROM reservations WHERE user_id=? ORDER BY id DESC",(session["user_id"],)).fetchall(); con.close()
    return render_template("reservation.html",reservations=rows,today=date.today().isoformat())

@app.route("/review/<int:order_id>",methods=["GET","POST"])
@login_required
def review(order_id):
    con=db(); order=con.execute("SELECT * FROM orders WHERE id=? AND user_id=? AND order_status='Completed'",(order_id,session["user_id"])).fetchone()
    if not order: con.close(); return redirect(url_for("orders"))
    if request.method=="POST":
        con.execute("INSERT INTO reviews(user_id,order_id,rating,comment) VALUES(?,?,?,?)",(session["user_id"],order_id,int(request.form["rating"]),request.form["comment"].strip()))
        con.commit(); con.close(); return redirect(url_for("index"))
    con.close(); return render_template("review.html",order=order)

# Admin
@app.route("/admin")
@admin_required
def admin_dashboard():
    con=db()
    stats=[
      (con.execute("SELECT COUNT(*) FROM users WHERE role='customer'").fetchone()[0],"Customers"),
      (con.execute("SELECT COUNT(*) FROM orders").fetchone()[0],"Total Orders"),
      (con.execute("SELECT COUNT(*) FROM orders WHERE DATE(created_at)=DATE('now','localtime')").fetchone()[0],"Today's Orders"),
      (con.execute("SELECT COUNT(*) FROM menu_items").fetchone()[0],"Menu Items"),
      (f"₹{con.execute('SELECT COALESCE(SUM(total_amount),0) FROM orders').fetchone()[0]:.2f}","Revenue"),
      (con.execute("SELECT COUNT(*) FROM orders WHERE order_status!='Completed'").fetchone()[0],"Pending Orders")]
    con.close(); return render_template("admin/dashboard.html",stats=stats)

@app.route("/admin/menu",methods=["GET","POST"])
@admin_required
def admin_menu():
    con=db()
    if request.method=="POST":
        con.execute("INSERT INTO menu_items(name,category,description,price,image) VALUES(?,?,?,?,?)",
                    (request.form["name"],request.form["category"],request.form["description"],float(request.form["price"]),request.form.get("image","")))
        con.commit()
    items=con.execute("SELECT * FROM menu_items ORDER BY id DESC").fetchall(); con.close()
    return render_template("admin/menu.html",items=items,categories=["Coffee","Tea","Snacks","Burgers","Pizza","Desserts","Drinks"])

@app.route("/admin/menu/<int:item_id>/toggle")
@admin_required
def toggle_menu(item_id):
    con=db(); con.execute("UPDATE menu_items SET is_available=1-is_available WHERE id=?",(item_id,)); con.commit(); con.close(); return redirect(url_for("admin_menu"))

@app.route("/admin/menu/<int:item_id>/delete")
@admin_required
def delete_menu(item_id):
    con=db(); con.execute("DELETE FROM menu_items WHERE id=?",(item_id,)); con.commit(); con.close(); return redirect(url_for("admin_menu"))

@app.route("/admin/orders",methods=["GET","POST"])
@admin_required
def admin_orders():
    con=db()
    if request.method=="POST":
        con.execute("UPDATE orders SET order_status=? WHERE id=?",(request.form["order_status"],request.form["order_id"])); con.commit()
    orders=con.execute("SELECT o.*,u.name FROM orders o JOIN users u ON o.user_id=u.id ORDER BY o.id DESC").fetchall(); con.close()
    return render_template("admin/orders.html",orders=orders,statuses=["Placed","Preparing","Ready","Completed"])

@app.route("/admin/reservations")
@admin_required
def admin_reservations():
    con=db(); rows=con.execute("SELECT r.*,u.name,u.mobile FROM reservations r JOIN users u ON r.user_id=u.id ORDER BY r.id DESC").fetchall(); con.close()
    return render_template("admin/reservations.html",reservations=rows)

@app.route("/admin/reservations/<int:rid>/<status>")
@admin_required
def reservation_status(rid,status):
    if status in ("Confirmed","Cancelled"):
        con=db(); con.execute("UPDATE reservations SET status=? WHERE id=?",(status,rid)); con.commit(); con.close()
    return redirect(url_for("admin_reservations"))

if __name__=="__main__":
    init_db()
    app.run(debug=True)
