# AWS Capstone Project
# Flask AI Marketing Platform – AWS Deployment Version
# Uses DynamoDB + SNS

from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
import boto3
import uuid
import hashlib
from datetime import datetime

# -------------------------
# CONFIG
# -------------------------

REGION = "us-east-1"
SNS_TOPIC_ARN = "PASTE_YOUR_SNS_TOPIC_ARN_HERE"

app = Flask(__name__)
app.secret_key = "aws-secret-key"

# -------------------------
# AWS CLIENTS
# -------------------------

dynamodb = boto3.resource("dynamodb", region_name=REGION)
sns = boto3.client("sns", region_name=REGION)

# DynamoDB Tables
users_table = dynamodb.Table("Users")
customers_table = dynamodb.Table("Customers")
campaigns_table = dynamodb.Table("Campaigns")

# -------------------------
# HELPERS
# -------------------------

def hash_password(pwd):
    return hashlib.sha256(pwd.encode()).hexdigest()

def send_sns(msg):
    sns.publish(
        TopicArn=SNS_TOPIC_ARN,
        Message=msg
    )

def login_required(f):
    from functools import wraps
    @wraps(f)
    def wrap(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrap

# -------------------------
# MOCK AI (Replace Later with Bedrock / Personalize)
# -------------------------

def ai_content(name, pref, channel):
    if channel == "email":
        return f"Hi {name}, special offer on {pref}!"
    if channel == "sms":
        return f"{name}! Flash sale on {pref}"
    return f"{name}, your VIP deal awaits!"

def ai_recommend():
    return {
        "products": ["Premium Plan", "VIP Pack"],
        "content": "Limited offer!",
        "urgency": "24 hours"
    }

# =========================
# ROUTES
# =========================

@app.route("/")
def home():
    return render_template("home.html")

# -------------------------
# SIGNUP
# -------------------------

@app.route("/signup", methods=["GET","POST"])
def signup():
    if request.method == "POST":

        uid = str(uuid.uuid4())

        users_table.put_item(Item={
            "UserID": uid,
            "Name": request.form["name"],
            "Email": request.form["email"],
            "Password": hash_password(request.form["password"]),
            "CreatedAt": datetime.now().isoformat()
        })

        send_sns("New user signup")

        flash("Account created")
        return redirect(url_for("login"))

    return render_template("signup.html")

# -------------------------
# LOGIN
# -------------------------

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method == "POST":

        email = request.form["email"]
        pwd = hash_password(request.form["password"])

        resp = users_table.scan()

        for u in resp["Items"]:
            if u["Email"] == email and u["Password"] == pwd:
                session["user_id"] = u["UserID"]
                session["email"] = email
                return redirect(url_for("dashboard"))

        flash("Invalid Login")

    return render_template("login.html")

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

# -------------------------
# DASHBOARD
# -------------------------

@app.route("/dashboard")
@login_required
def dashboard():

    customers = customers_table.scan()["Items"]
    campaigns = campaigns_table.scan()["Items"]

    active = [c for c in campaigns if c["Status"]=="active"]

    return render_template("dashboard.html",
        total_customers=len(customers),
        total_campaigns=len(campaigns),
        active_campaigns=len(active)
    )

# -------------------------
# CUSTOMERS
# -------------------------

@app.route("/customers")
@login_required
def customers():
    data = customers_table.scan()["Items"]
    return render_template("customers.html", customers=data)

@app.route("/customers/add", methods=["POST"])
@login_required
def add_customer():

    cid = str(uuid.uuid4())

    customers_table.put_item(Item={
        "CustomerID": cid,
        "name": request.form["name"],
        "email": request.form["email"],
        "preferences": request.form["preferences"],
        "lifetime_value": float(request.form["lifetime_value"]),
        "created": datetime.now().isoformat()
    })

    flash("Customer Added")
    return redirect(url_for("customers"))

# -------------------------
# CAMPAIGN
# -------------------------

@app.route("/campaign/new")
@login_required
def new_campaign():
    cust = customers_table.scan()["Items"]
    return render_template("campaign.html", customers=cust)

@app.route("/campaign/create", methods=["POST"])
@login_required
def create_campaign():

    camp_id = str(uuid.uuid4())
    customer_ids = request.form.getlist("customers")

    personalized = {}

    for cid in customer_ids:
        cust = customers_table.get_item(Key={"CustomerID":cid})["Item"]
        personalized[cid] = ai_content(cust["name"], cust["preferences"], request.form["type"])

    campaigns_table.put_item(Item={
        "CampaignID": camp_id,
        "name": request.form["name"],
        "type": request.form["type"],
        "TargetCustomers": customer_ids,
        "Personalized": personalized,
        "Status":"active",
        "CreatedAt": datetime.now().isoformat()
    })

    send_sns("New Campaign Created")

    flash("Campaign Created")
    return redirect(url_for("campaign_history"))

@app.route("/campaign/history")
@login_required
def campaign_history():
    camps = campaigns_table.scan()["Items"]
    return render_template("campaign_history.html", campaigns=camps)

# -------------------------
# API
# -------------------------

@app.route("/api/recommendations/<cid>")
@login_required
def api(cid):
    return jsonify(ai_recommend())

# -------------------------
# RUN
# -------------------------

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
