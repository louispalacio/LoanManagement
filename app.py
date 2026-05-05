from flask import Flask, render_template, request, url_for, session, redirect, Response , flash
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import json
import os
import csv
import io
from reportlab.platypus import SimpleDocTemplate, Table
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
import random
import smtplib
from email.mime.text import MIMEText

# EMAIL_ADDRESS = "jokermamba7@gmail.com"
# EMAIL_PASSWORD = "ikrn efad zell xchv"

EMAIL_ADDRESS = "palacio.jlj@shc.edu.ph"
EMAIL_PASSWORD = "sari tcof gplh dlkv"


def send_email_notif(receiver, subject, message):
    
    msg = MIMEText(message)
    msg["Subject"] = subject
    msg["From"] = EMAIL_ADDRESS
    msg["To"] = receiver
    
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
            smtp.login(EMAIL_ADDRESS,EMAIL_PASSWORD)
            smtp.send_message(msg)
    except Exception as e:
        print("Email error:", e)

app = Flask(__name__)
app.secret_key = 'privateKey'

DATA_FILE = 'storage.json'
accounts = []


class Account:
    def __init__(self, name, balance, email, pin, account_number=None, is_hashed = False):
        self.name = name
        self.balance = balance
        self.email = email
        self.account_number = account_number if account_number else self.generate_account_number()
        
        if is_hashed:
            self.__pin_hash= pin
        else:
            self.__pin_hash = generate_password_hash(str(pin)) 
        self.transaction = []
        # stores all loan applications for this account
        self.loans = []

   
    def _get_timestamp(self):
        return datetime.now().strftime("%Y-%m-%dT%H:%M")

    @staticmethod
    def generate_account_number():
        return str(random.randint(100000000000,999999999999))

    def verify_pin(self, pin):
        return check_password_hash(self.__pin_hash, str(pin))

    def deposit(self, amount):
        if amount > 0:
            self.balance += amount
            self.transaction.append(f"[{self._get_timestamp()}] | Deposit: ${amount} to account")
            return True
        return False

    def withdraw(self, amount):
        if 0 < amount <= self.balance:
            self.balance -= amount
            self.transaction.append(f"[{self._get_timestamp()}] | Withdraw: ${amount} to account")
            return True
        return False

    def fund_transfer(self, receiver, amount):
        if amount <= 0 or amount > self.balance:
            return False
        time_str = self._get_timestamp()
        self.balance -= amount
        receiver.balance += amount
        self.transaction.append(f"[{ time_str }]Transferred: ${amount} to {receiver.name}.")
        receiver.transaction.append(f"[{ time_str }] Received ${amount} from {self.name}.")
        return True

    #  Submit a loan application with a stated purpose
    def apply_loan(self, amount, purpose):
        if amount <= 0:
            return False
        loan = {
            'loan_id': str(random.randint(100000, 999999)),
            'amount': amount,
            'purpose': purpose,
            'status': 'pending',
            'timestamp': self._get_timestamp()
        }
        self.loans.append(loan)
        self.transaction.append(f"[{self._get_timestamp()}] | Loan Application: ${amount} for '{purpose}' - Pending Review")
        return True

    # Make a loan repayment deducted from current balance
    def make_repayment(self, amount):
        if 0 < amount <= self.balance:
            self.balance -= amount
            self.transaction.append(f"[{self._get_timestamp()}] | Loan Repayment: ${amount} paid")
            return True
        return False

    def to_dict(self):
        return {
            'name': self.name,
            'balance': self.balance,
            'email': self.email,
            'account_number': self.account_number,
            'pin': self.__pin_hash,
            'transaction': self.transaction,
            # persist loan list alongside account data
            'loans': self.loans
        }

    @staticmethod
    def from_dict(data):
        acc = Account(data['name'], data['balance'], data['email'], data['pin'], data['account_number'], is_hashed = True)
        acc.transaction = data.get('transaction', [])
        # load saved loans; default to empty list for existing accounts
        acc.loans = data.get('loans', [])
        return acc

def load_accounts():
    global accounts
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, 'r') as file:
                content = file.read()
                if not content:
                    accounts = []
                    return
                data = json.loads(content)
                accounts = [Account.from_dict(acc) for acc in data]

        except (json.JSONDecodeError, ValueError):
           accounts = []


def save_accounts():
    with open(DATA_FILE, 'w') as file:
        json.dump([acc.to_dict() for acc in accounts], file)


def find_account(name):
    for acc in accounts:
        if acc.name == name:
            return acc
    return None


load_accounts()


@app.route('/', methods=['GET', 'POST'])
def index():
    if request.method == 'POST':
        name = request.form['name']
        pin = request.form['pin']
        account = find_account(name)
        if account and account.verify_pin(pin):
            session['user'] = name
            flash(f'Logged in as {name}', 'success')
            return redirect(url_for('dashboard'))
        flash('Invalid Login Credentials', 'error')

    return render_template('index.html')


@app.route('/create', methods=['GET', 'POST'])
def create():
    if request.method == 'POST':
        name = request.form['name']
        balance = float(request.form['balance'])
        email = request.form['email']
        pin = request.form['pin']

        if find_account(name):
            flash("Account already exists", 'error')
            return redirect(url_for('create')) 

        accounts.append(Account(name, balance, email, pin))
        save_accounts()
        flash('Account Created Successfully', 'success')
        return redirect(url_for('index'))

    return render_template('create_account.html')


@app.route('/login')
def login():
    return redirect(url_for('index'))


@app.route('/dashboard', methods=['GET', 'POST'])
def dashboard():
    if 'user' not in session:
        return redirect(url_for('index'))

    account = find_account(session['user'])

    if request.method == 'POST':
        action = request.form['action']
        amount = float(request.form['amount'])

        if action == "deposit":
            if account.deposit(amount):
                send_email_notif( 
                                 account.email,
                                 "Deposit Successful",
                                 f"""
                                 Dear {account.name},
                                 
                                 Your account has been credited
                                 with Amount: ${amount}
                                 New Balance: ${account.balance}
                                 
                                 Thank You!
                                 This is an auto-generated email""")

        elif action == 'withdraw':
            account.withdraw(amount)

        # handle loan application submitted from the dashboard
        elif action == 'apply_loan':
            purpose = request.form.get('purpose', 'General')
            if account.apply_loan(amount, purpose):
                send_email_notif(
                    account.email,
                    "Loan Application Received",
                    f"""
                    Dear {account.name},
                    
                    Your loan application has been received and is under review.
                    Amount Requested: ${amount}
                    Purpose: {purpose}
                    Status: Pending Review
                    
                    You will be notified once the admin reviews your application.
                    This is an auto-generated email.""")
                flash('Loan application submitted successfully', 'success')
            else:
                flash('Invalid loan amount', 'error')

        # handle loan repayment submitted from the dashboard
        elif action == 'repayment':
            if account.make_repayment(amount):
                flash(f'Loan repayment of ${amount} recorded successfully', 'success')
            else:
                flash('Insufficient balance or invalid amount', 'error')

        save_accounts()

    return render_template('dashboard.html', 
                           balance = account.balance, 
                           transaction = account.transaction, 
                           account=account)

@app.route('/transfer', methods=['GET', 'POST'])
def transfer():
    if 'user' not in session:
        return redirect(url_for('index'))

    sender = find_account(session['user'])

    if request.method == 'POST': 
        receiver_name = request.form['receiver']
        amount = float(request.form['amount'])

        receiver = find_account(receiver_name)

        if receiver and sender.fund_transfer(receiver, amount):
            save_accounts()
            return redirect(url_for('dashboard'))

        return 'Transfer Failed'

    return render_template('transfer.html', account=accounts)

@app.route('/logout')
def logout():
    session.pop('user', None)
    flash('Successfully Logged Out', 'success')
    return redirect(url_for('index'))

@app.route('/download_statement')
def download_statement():
    if 'user' not in session:
        return redirect(url_for('index'))
    
    account = find_account(session['user'])
    if not account:
        flash('Account not Found', 'error')
        return redirect(url_for('index'))
    
    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(['Date/Time', 'Transaction Details'])

    for tx in account.transaction:
        if "]" in tx:
            parts = tx.split("]", 1)
            date = parts[0].replace("[","")
            details = parts[1].strip()
            writer.writerow([date, details])
        else:
            writer.writerow(["N/A", tx])

    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=soa.csv"}
    )

@app.route("/download_pdf_format")
def download_pdf_format():

    if "user" not in session:
        return redirect(url_for("index"))
    
    account = find_account(session["user"])
    buffer = io.BytesIO()
    data = [["Date/Time", "Transaction Details"]]

    for tx in account.transaction:
        if "]" in tx:
            parts = tx.split("]", 1)
            date = parts[0].replace("[","")
            details = parts[1].strip()
            data.append([date, details])

    pdf = SimpleDocTemplate(buffer, pagesize=letter)
    table = Table(data)
    pdf.build([table])

    buffer.seek(0)

    return Response(
        buffer.getvalue(),
        mimetype="application/pdf",
        headers={"Content-Disposition": "attachment; filename=soa.pdf"}
    )

@app.route("/admin")
def admin():
    if "user" not in session:
        return redirect(url_for("index"))
    if session["user"] != "admin_user":
        return "Unauthorized"
    
    return render_template("admin.html", account = accounts)

# Admin route to approve or reject a specific loan application
@app.route("/admin/loan_action", methods=["POST"])
def loan_action():
    if "user" not in session:
        return redirect(url_for("index"))
    if session["user"] != "admin_user":
        return "Unauthorized"

    account_name = request.form["account_name"]
    loan_id = request.form["loan_id"]
    action = request.form["action"]

    account = find_account(account_name)
    if not account:
        flash("Account not found", "error")
        return redirect(url_for("admin"))

    # find the matching loan by loan_id and update its status
    for loan in account.loans:
        if loan["loan_id"] == loan_id:
            if action == "approve":
                loan["status"] = "approved"
                # credit approved loan amount directly to account balance
                account.balance += loan["amount"]
                account.transaction.append(
                    f"[{account._get_timestamp()}] | Loan Approved: ${loan['amount']} credited to account"
                )
                send_email_notif(
                    account.email,
                    "Loan Application Approved",
                    f"""
                    Dear {account.name},
                    
                    Your loan application has been approved.
                    Amount Credited: ${loan['amount']}
                    New Balance: ${account.balance}
                    
                    Thank You!
                    This is an auto-generated email.""")
                flash(f"Loan approved for {account_name}", "success")

            elif action == "reject":
                loan["status"] = "rejected"
                account.transaction.append(
                    f"[{account._get_timestamp()}] | Loan Rejected: ${loan['amount']} application denied"
                )
                send_email_notif(
                    account.email,
                    "Loan Application Rejected",
                    f"""
                    Dear {account.name},
                    
                    We regret to inform you that your loan application has been rejected.
                    Amount Requested: ${loan['amount']}
                    
                    Please contact support for more information.
                    This is an auto-generated email.""")
                flash(f"Loan rejected for {account_name}", "error")
            break

    save_accounts()
    return redirect(url_for("admin"))

@app.route("/my_profile")
def profile():
    if "user" not in session:
        return redirect(url_for("index"))

    account = find_account(session["user"])
    
    return render_template("profile.html", account = account)

if __name__ == '__main__':
    app.run(debug=True)
