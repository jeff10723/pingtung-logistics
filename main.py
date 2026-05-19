from fastapi import FastAPI, Request, Form, Depends
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy.orm import Session
from datetime import datetime

from database import Base, engine, get_db
from models import User, LogisticsOrder, AuditLog
from auth import hash_password, authenticate_user, get_current_user

app = FastAPI(title="屏東縣政府衛生局物流資訊彙整系統")

app.add_middleware(
    SessionMiddleware,
    secret_key="change-this-secret-key"
)

app.mount("/static", StaticFiles(directory="static"), name="static")

templates = Jinja2Templates(directory="templates")

Base.metadata.create_all(bind=engine)


DEPARTMENTS = [
    "疾管", "保健", "行政", "企劃", "醫政", "會計",
    "稽查", "食藥", "心毒", "人事", "檢驗"
]

ROUTE_LOCATIONS = {
    "屏北線": [
        "屏東市", "萬丹鄉", "新園鄉", "琉球鄉", "東港鎮",
        "林邊鄉", "佳冬鄉", "枋寮鄉", "枋山鄉", "車城鄉",
        "恆春鎮", "滿州鄉", "牡丹鄉", "獅子鄉", "春日鄉", "新埤鄉"
    ],
    "屏南線": [
        "長治鄉", "霧台鄉", "瑪家鄉", "三地門鄉", "鹽埔鄉",
        "高樹鄉", "里港鄉", "九如鄉", "竹田鄉", "潮州鎮",
        "崁頂鄉", "南州鄉", "來義鄉", "泰武鄉", "萬巒鄉",
        "內埔鄉", "麟洛鄉"
    ]
}

ORDER_STATUSES = [
    "草稿",
    "已送出",
    "已彙整",
    "已點收",
    "已完成",
    "已取消"
]


def init_default_users(db: Session):
    admin = db.query(User).filter(User.username == "admin").first()

    if not admin:
        admin_user = User(
            username="admin",
            password_hash=hash_password("admin123"),
            department="系統管理員",
            role="admin"
        )
        db.add(admin_user)

    for department in DEPARTMENTS:
        exists = db.query(User).filter(User.username == department).first()

        if not exists:
            user = User(
                username=department,
                password_hash=hash_password("123456"),
                department=department,
                role="department"
            )
            db.add(user)

    db.commit()


def write_audit_log(
    db: Session,
    request: Request,
    user,
    action: str,
    description: str
):
    ip_address = request.client.host if request.client else ""

    log = AuditLog(
        user_id=user.id if user else None,
        username=user.username if user else None,
        department=user.department if user else None,
        action=action,
        description=description,
        ip_address=ip_address
    )

    db.add(log)
    db.commit()


@app.on_event("startup")
def startup_event():
    from database import SessionLocal
    db = SessionLocal()
    init_default_users(db)
    db.close()


@app.get("/")
def home(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)

    if user:
        return RedirectResponse("/logistics", status_code=302)

    return RedirectResponse("/login", status_code=302)


@app.get("/login")
def login_page(request: Request):
    return templates.TemplateResponse(
        request,
        "login.html",
        {
            "error": None
        }
    )


@app.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db)
):
    user = authenticate_user(db, username, password)

    if not user:
        fake_user = type("FakeUser", (), {
            "id": None,
            "username": username,
            "department": None
        })()

        write_audit_log(
            db,
            request,
            fake_user,
            "login_failed",
            f"登入失敗，帳號：{username}"
        )

        return templates.TemplateResponse(
            request,
            "login.html",
            {
                "error": "帳號或密碼錯誤"
            }
        )

    request.session["user_id"] = user.id
    request.session["username"] = user.username
    request.session["department"] = user.department
    request.session["role"] = user.role

    write_audit_log(
        db,
        request,
        user,
        "login_success",
        f"{user.department} 使用者登入成功"
    )

    return RedirectResponse("/logistics", status_code=302)


@app.get("/logout")
def logout(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)

    if user:
        write_audit_log(
            db,
            request,
            user,
            "logout",
            f"{user.department} 使用者登出"
        )

    request.session.clear()
    return RedirectResponse("/login", status_code=302)


@app.get("/logistics")
def logistics_list(
    request: Request,
    date: str = "",
    route: str = "",
    status: str = "",
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)

    if not user:
        return RedirectResponse("/login", status_code=302)

    query = db.query(LogisticsOrder)

    if user.role != "admin":
        query = query.filter(LogisticsOrder.department == user.department)

    if date:
        try:
            filter_date = datetime.strptime(date, "%Y-%m-%d").date()
            query = query.filter(LogisticsOrder.delivery_date == filter_date)
        except ValueError:
            pass

    if route:
        query = query.filter(LogisticsOrder.route_type == route)

    if status:
        query = query.filter(LogisticsOrder.status == status)

    orders = query.order_by(LogisticsOrder.delivery_date.desc()).all()

    return templates.TemplateResponse(
        request,
        "logistics_list.html",
        {
            "user": user,
            "orders": orders,
            "date": date,
            "route": route,
            "status": status,
            "statuses": ORDER_STATUSES
        }
    )


@app.get("/logistics/create")
def logistics_create_page(
    request: Request,
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)

    if not user:
        return RedirectResponse("/login", status_code=302)

    return templates.TemplateResponse(
        request,
        "logistics_form.html",
        {
            "user": user,
            "order": None,
            "route_locations": ROUTE_LOCATIONS,
            "mode": "create"
        }
    )


@app.post("/logistics/create")
def logistics_create(
    request: Request,
    handler_name: str = Form(...),
    delivery_date: str = Form(...),
    route_type: str = Form(...),
    delivery_location: str = Form(...),
    item_name: str = Form(...),
    quantity: float = Form(...),
    unit: str = Form(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)

    if not user:
        return RedirectResponse("/login", status_code=302)

    order = LogisticsOrder(
        department=user.department,
        handler_name=handler_name,
        delivery_date=datetime.strptime(delivery_date, "%Y-%m-%d").date(),
        route_type=route_type,
        delivery_location=delivery_location,
        item_name=item_name,
        quantity=quantity,
        unit=unit,
        status="草稿",
        created_by=user.id
    )

    db.add(order)
    db.commit()
    db.refresh(order)

    write_audit_log(
        db,
        request,
        user,
        "create_order",
        f"新增物流單 #{order.id}，地點：{delivery_location}，品項：{item_name}，數量：{quantity}{unit}"
    )

    return RedirectResponse("/logistics", status_code=302)


@app.get("/logistics/{order_id}/edit")
def logistics_edit_page(
    order_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)

    if not user:
        return RedirectResponse("/login", status_code=302)

    order = db.query(LogisticsOrder).filter(LogisticsOrder.id == order_id).first()

    if not order:
        return RedirectResponse("/logistics", status_code=302)

    if user.role != "admin" and order.department != user.department:
        return RedirectResponse("/logistics", status_code=302)

    return templates.TemplateResponse(
        request,
        "logistics_form.html",
        {
            "user": user,
            "order": order,
            "route_locations": ROUTE_LOCATIONS,
            "mode": "edit"
        }
    )


@app.post("/logistics/{order_id}/edit")
def logistics_edit(
    order_id: int,
    request: Request,
    handler_name: str = Form(...),
    delivery_date: str = Form(...),
    route_type: str = Form(...),
    delivery_location: str = Form(...),
    item_name: str = Form(...),
    quantity: float = Form(...),
    unit: str = Form(...),
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)

    if not user:
        return RedirectResponse("/login", status_code=302)

    order = db.query(LogisticsOrder).filter(LogisticsOrder.id == order_id).first()

    if not order:
        return RedirectResponse("/logistics", status_code=302)

    if user.role != "admin" and order.department != user.department:
        return RedirectResponse("/logistics", status_code=302)

    order.handler_name = handler_name
    order.delivery_date = datetime.strptime(delivery_date, "%Y-%m-%d").date()
    order.route_type = route_type
    order.delivery_location = delivery_location
    order.item_name = item_name
    order.quantity = quantity
    order.unit = unit

    db.commit()

    write_audit_log(
        db,
        request,
        user,
        "update_order",
        f"修改物流單 #{order.id}，地點：{delivery_location}，品項：{item_name}"
    )

    return RedirectResponse("/logistics", status_code=302)


@app.post("/logistics/{order_id}/status")
def update_order_status(
    order_id: int,
    request: Request,
    status: str = Form(...),
    driver_checked_by: str = Form(""),
    signed_by: str = Form(""),
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)

    if not user:
        return RedirectResponse("/login", status_code=302)

    order = db.query(LogisticsOrder).filter(LogisticsOrder.id == order_id).first()

    if not order:
        return RedirectResponse("/logistics", status_code=302)

    if user.role != "admin" and order.department != user.department:
        return RedirectResponse("/logistics", status_code=302)

    if status not in ORDER_STATUSES:
        return RedirectResponse("/logistics", status_code=302)

    order.status = status

    if status == "已點收":
        order.driver_checked_by = driver_checked_by or user.username
        order.driver_checked_at = datetime.now()

    if status == "已完成":
        order.signed_by = signed_by or user.username
        order.signed_at = datetime.now()

    db.commit()

    write_audit_log(
        db,
        request,
        user,
        "update_status",
        f"物流單 #{order.id} 狀態更新為：{status}"
    )

    return RedirectResponse("/logistics", status_code=302)


@app.post("/logistics/{order_id}/delete")
def logistics_delete(
    order_id: int,
    request: Request,
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)

    if not user:
        return RedirectResponse("/login", status_code=302)

    order = db.query(LogisticsOrder).filter(LogisticsOrder.id == order_id).first()

    if not order:
        return RedirectResponse("/logistics", status_code=302)

    if user.role != "admin" and order.department != user.department:
        return RedirectResponse("/logistics", status_code=302)

    description = f"刪除物流單 #{order.id}，地點：{order.delivery_location}，品項：{order.item_name}"

    db.delete(order)
    db.commit()

    write_audit_log(
        db,
        request,
        user,
        "delete_order",
        description
    )

    return RedirectResponse("/logistics", status_code=302)


@app.get("/reports/summary")
def report_summary(
    request: Request,
    date: str = "",
    route: str = "",
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)

    if not user:
        return RedirectResponse("/login", status_code=302)

    orders = []

    if date and route:
        try:
            filter_date = datetime.strptime(date, "%Y-%m-%d").date()

            query = db.query(LogisticsOrder).filter(
                LogisticsOrder.delivery_date == filter_date,
                LogisticsOrder.route_type == route
            )

            orders = query.order_by(
                LogisticsOrder.delivery_location.asc(),
                LogisticsOrder.item_name.asc()
            ).all()

            write_audit_log(
                db,
                request,
                user,
                "view_report",
                f"查看物流彙整表，日期：{date}，路線：{route}"
            )
        except ValueError:
            orders = []

    return templates.TemplateResponse(
        request,
        "report_summary.html",
        {
            "user": user,
            "orders": orders,
            "date": date,
            "route": route
        }
    )


@app.get("/audit-logs")
def audit_logs(
    request: Request,
    db: Session = Depends(get_db)
):
    user = get_current_user(request, db)

    if not user:
        return RedirectResponse("/login", status_code=302)

    if user.role != "admin":
        return RedirectResponse("/logistics", status_code=302)

    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(200).all()

    return templates.TemplateResponse(
        request,
        "audit_logs.html",
        {
            "user": user,
            "logs": logs
        }
    )