"""Seed realistic Indian campus data into PostgreSQL if empty."""

from datetime import datetime, timedelta, timezone
import random
import uuid

from sqlalchemy.orm import Session

from app.auth import hash_password, hash_token
from app.models import (
    ChallengeProgress,
    College,
    CommunityPost,
    Complaint,
    Coupon,
    DeliveryAssignment,
    DeliveryPartnerProfile,
    FoodCategory,
    FoodInventory,
    GroupOrder,
    GroupOrderCartItem,
    GroupOrderMember,
    LoyaltyTransaction,
    MenuItem,
    Notification,
    Order,
    OrderItem,
    OrderStatusHistory,
    Payment,
    Permission,
    PickupPoint,
    QrToken,
    Restaurant,
    Review,
    Role,
    RolePermission,
    SurplusItem,
    SystemSetting,
    User,
    WeeklyChallenge,
)


def _seed_rbac_and_extensions(db: Session) -> None:
    """Idempotently populate RBAC roles/permissions, settings, categories, inventory, and rider profiles."""
    now = datetime.now(timezone.utc)

    # 1. Roles & Permissions
    role_defs = {
        "student": "Campus student discovering meals, ordering & joining group orders",
        "restaurant": "Approved restaurant partner managing menus, orders & surplus",
        "delivery": "Approved campus delivery rider fulfilling pickup drops",
        "admin": "Platform operations administrator",
    }
    roles_map: dict[str, Role] = {}
    for r_name, r_desc in role_defs.items():
        role = db.query(Role).filter(Role.name == r_name).first()
        if not role:
            role = Role(name=r_name, description=r_desc)
            db.add(role)
            db.flush()
        roles_map[r_name] = role

    perm_defs = {
        "order:create": "Place individual, surplus, or group orders",
        "menu:manage": "Create and update own restaurant menu items",
        "surplus:create": "Publish surplus food listings",
        "delivery:accept": "Accept and complete assigned campus deliveries",
        "qr:verify": "Verify order pickup QR tokens",
        "admin:all": "Full platform administration",
    }
    perms_map: dict[str, Permission] = {}
    for p_code, p_desc in perm_defs.items():
        perm = db.query(Permission).filter(Permission.code == p_code).first()
        if not perm:
            perm = Permission(code=p_code, description=p_desc)
            db.add(perm)
            db.flush()
        perms_map[p_code] = perm

    role_perm_links = {
        "student": ["order:create"],
        "restaurant": ["menu:manage", "surplus:create", "qr:verify"],
        "delivery": ["delivery:accept", "qr:verify"],
        "admin": list(perm_defs.keys()),
    }
    for r_name, p_codes in role_perm_links.items():
        r_obj = roles_map[r_name]
        for p_code in p_codes:
            p_obj = perms_map[p_code]
            exists = (
                db.query(RolePermission)
                .filter(RolePermission.role_id == r_obj.id, RolePermission.permission_id == p_obj.id)
                .first()
            )
            if not exists:
                db.add(RolePermission(role_id=r_obj.id, permission_id=p_obj.id))

    # 2. System Settings
    default_settings = {
        "gst_rate_percent": ("5", "Campus food GST percentage applied at checkout"),
        "group_max_discount_percent": ("17", "Maximum group order discount cap"),
        "platform_fee_percent": ("5", "Platform service fee deducted in settlement"),
    }
    for k, (val, desc) in default_settings.items():
        if not db.query(SystemSetting).filter(SystemSetting.key == k).first():
            db.add(SystemSetting(key=k, value=val, description=desc))

    # 3. Food Categories & Inventory backfill
    categories = [
        "South Indian",
        "North Indian",
        "Rice Bowls",
        "Wraps",
        "Biryani",
        "Snacks",
        "Combos",
        "Beverages",
        "Indo-Chinese",
        "Student Specials",
    ]
    cat_map: dict[str, FoodCategory] = {}
    for idx, cname in enumerate(categories):
        slug = cname.lower().replace(" ", "-")
        cat = db.query(FoodCategory).filter(FoodCategory.slug == slug).first()
        if not cat:
            cat = FoodCategory(name=cname, slug=slug, display_order=idx)
            db.add(cat)
            db.flush()
        cat_map[cname.lower()] = cat

    for mi in db.query(MenuItem).all():
        if mi.category_id is None and mi.category.lower() in cat_map:
            mi.category_id = cat_map[mi.category.lower()].id
        if "combo" in mi.category.lower() or "thali" in mi.name.lower() or "+" in mi.name:
            mi.is_combo = True
        if not db.query(FoodInventory).filter(FoodInventory.menu_item_id == mi.id).first():
            db.add(FoodInventory(menu_item_id=mi.id, daily_limit=100, available_quantity=100))

    # 4. Delivery Partner Profiles
    for du in db.query(User).filter(User.role == "delivery").all():
        if not db.query(DeliveryPartnerProfile).filter(DeliveryPartnerProfile.user_id == du.id).first():
            db.add(
                DeliveryPartnerProfile(
                    user_id=du.id,
                    vehicle_type="e-bicycle",
                    vehicle_number="TN-09-EV-2026",
                    license_number="DL-IITM-001",
                    approval_status="approved" if du.is_verified else "pending",
                    is_available=True,
                )
            )

    # 5. Backfill seeded surplus safety_status & active order QR/delivery records
    for si in db.query(SurplusItem).all():
        if si.safety_checked and si.safety_status == "pending_inspection":
            si.safety_status = "approved"
            si.inspected_at = now

    for order in db.query(Order).all():
        if not order.qr_expires_at:
            order.qr_expires_at = order.created_at + timedelta(days=30) if order.created_at else now + timedelta(days=30)
        if not db.query(QrToken).filter(QrToken.order_id == order.id).first():
            db.add(
                QrToken(
                    order_id=order.id,
                    token_hash=hash_token(order.qr_token),
                    token_hint=f"...{order.qr_token[-6:]}",
                    status="used" if order.qr_verified else "active",
                    expires_at=order.qr_expires_at,
                    used_at=order.updated_at if order.qr_verified else None,
                )
            )
        if not db.query(DeliveryAssignment).filter(DeliveryAssignment.order_id == order.id).first():
            rest = db.query(Restaurant).filter(Restaurant.id == order.restaurant_id).first()
            pp = db.query(PickupPoint).filter(PickupPoint.id == order.pickup_point_id).first()
            db.add(
                DeliveryAssignment(
                    order_id=order.id,
                    delivery_partner_id=order.delivery_partner_id,
                    status="delivered" if order.status == "delivered" else "assigned",
                    pickup_address=rest.address if rest else "Campus Partner",
                    drop_address=f"{pp.name}, {pp.landmark}" if pp else "Campus Pickup",
                    rider_earning=28.0,
                )
            )
        if not db.query(OrderStatusHistory).filter(OrderStatusHistory.order_id == order.id).first():
            db.add(
                OrderStatusHistory(
                    order_id=order.id,
                    from_status=None,
                    to_status=order.status,
                    changed_by_user_id=order.user_id,
                    notes="Seeded campus order",
                    created_at=order.created_at or now,
                )
            )
        if order.status == "delivered" and order.payment_status == "pending":
            order.payment_status = "paid"

    db.commit()


def seed_database(db: Session) -> None:
    """Populate initial campus ecosystem data when the database has no colleges."""
    if db.query(College).first():
        _seed_rbac_and_extensions(db)
        return

    now = datetime.now(timezone.utc)

    # 1. Colleges & Pickup Points
    iit_m = College(
        name="IIT Madras",
        short_name="IITM",
        city="Chennai",
        email_domain="smail.iitm.ac.in",
        address="Sardar Patel Rd, Adyar, Chennai, TN 600036",
    )
    nit_t = College(
        name="NIT Tiruchirappalli",
        short_name="NITT",
        city="Tiruchirappalli",
        email_domain="nitt.edu",
        address="Tanjore Main Rd, NH83, Tiruchirappalli, TN 620015",
    )
    vit_v = College(
        name="VIT Vellore",
        short_name="VIT",
        city="Vellore",
        email_domain="vitstudent.ac.in",
        address="Katpadi, Vellore, TN 632014",
    )
    db.add_all([iit_m, nit_t, vit_v])
    db.flush()

    pickup_specs = [
        (iit_m.id, "Ganga Hostel Gate", "Hostel", "Opposite Ganga Mess Wing"),
        (iit_m.id, "Himalaya Food Court", "Food Court", "Central Dining Plaza"),
        (iit_m.id, "Central Library Steps", "Library", "Near Main Reading Hall"),
        (iit_m.id, "Computer Science Block", "Department", "BSB Entrance"),
        (nit_t.id, "Amber Hostel Zone", "Hostel", "Amber B-Block Gate"),
        (nit_t.id, "Orion Academic Complex", "Department", "Orion Porch"),
        (nit_t.id, "NITT Main Gate Drop", "Gate", "Security Cabin 2"),
        (vit_v.id, "Men's Hostel Q-Block", "Hostel", "Q-Block Courtyard"),
        (vit_v.id, "Silver Jubilee Tower", "Department", "SJT Ground Lobby"),
        (vit_v.id, "Ladies Hostel Main Gate", "Hostel", "LH Block C Gate"),
    ]
    pickups: dict[int, list[PickupPoint]] = {iit_m.id: [], nit_t.id: [], vit_v.id: []}
    for cid, name, ztype, landmark in pickup_specs:
        pp = PickupPoint(
            college_id=cid, name=name, zone_type=ztype, landmark=landmark, capacity_per_slot=40
        )
        db.add(pp)
        db.flush()
        pickups[cid].append(pp)

    # 2. Users across all 4 roles
    demo_pw = hash_password("Campus@123")
    student_1 = User(
        name="Aarav Sharma",
        email="aarav@smail.iitm.ac.in",
        password_hash=demo_pw,
        role="student",
        college_id=iit_m.id,
        college_email="aarav@smail.iitm.ac.in",
        is_verified=True,
        verification_status="verified",
        hostel_or_building="Ganga Hostel",
        dietary_preference="all",
        daily_budget=150.0,
        loyalty_points=420,
        loyalty_tier="Silver",
        referral_code="AARAV26",
    )
    student_2 = User(
        name="Diya Nair",
        email="diya@smail.iitm.ac.in",
        password_hash=demo_pw,
        role="student",
        college_id=iit_m.id,
        college_email="diya@smail.iitm.ac.in",
        is_verified=True,
        verification_status="verified",
        hostel_or_building="Sarayu Hostel",
        dietary_preference="veg",
        daily_budget=120.0,
        loyalty_points=680,
        loyalty_tier="Gold",
        referral_code="DIYA26",
    )
    student_3 = User(
        name="Rohan Verma",
        email="rohan@nitt.edu",
        password_hash=demo_pw,
        role="student",
        college_id=nit_t.id,
        college_email="rohan@nitt.edu",
        is_verified=False,
        verification_status="pending",
        hostel_or_building="Amber Hostel",
        dietary_preference="non_veg",
        daily_budget=180.0,
        loyalty_points=150,
        loyalty_tier="Bronze",
        referral_code="ROHAN26",
    )
    partner_1 = User(
        name="Karthik Meals Partner",
        email="partner@campusbites.in",
        password_hash=demo_pw,
        role="restaurant",
        college_id=iit_m.id,
        is_verified=True,
        verification_status="verified",
        referral_code="PARTNER1",
    )
    partner_2 = User(
        name="NITT Canteen Hub",
        email="partner@nittcanteen.in",
        password_hash=demo_pw,
        role="restaurant",
        college_id=nit_t.id,
        is_verified=True,
        verification_status="verified",
        referral_code="PARTNER2",
    )
    delivery_1 = User(
        name="Vikram Rider",
        email="rider@swiggycampus.in",
        password_hash=demo_pw,
        role="delivery",
        college_id=iit_m.id,
        is_verified=True,
        verification_status="verified",
        referral_code="RIDER1",
    )
    admin_1 = User(
        name="Campus Ops Admin",
        email="admin@swiggycampus.in",
        password_hash=demo_pw,
        role="admin",
        college_id=None,
        is_verified=True,
        verification_status="verified",
        referral_code="ADMIN01",
    )
    db.add_all([student_1, student_2, student_3, partner_1, partner_2, delivery_1, admin_1])
    db.flush()

    # 3. Restaurants & Menus
    restaurants_data = [
        {
            "owner_id": partner_1.id,
            "college_id": iit_m.id,
            "name": "Campus Tiffin Express",
            "cuisine": "South Indian, Meals",
            "description": "Pocket-friendly dosas, idlis & mini meals tailored for hostel budgets.",
            "address": "Adyar Gate Road, Chennai",
            "distance_km": 0.6,
            "avg_prep_mins": 14,
            "delivery_fee": 10.0,
            "rating": 4.6,
            "total_ratings": 412,
            "delivers_late_night": True,
            "menu": [
                ("2 Idli + Vada Combo", "Steamed idlis with crispy medu vada & sambar", "South Indian", "breakfast", 45, 65, True, True, 320, "budget,light,south-indian"),
                ("Masala Dosa Student Pack", "Crispy ghee masala dosa with 2 chutneys", "South Indian", "breakfast", 59, 85, True, True, 410, "breakfast,crispy,popular"),
                ("Mini Curd Rice & Pickle", "Cooling curd rice bowl with fried chillies", "Rice Bowls", "lunch", 49, 70, True, True, 360, "budget,cooling,comfort"),
                ("Student Veg Thali", "2 chapati, rice, dal, sabzi, curd & sweet", "Combos", "lunch", 95, 135, True, True, 680, "thali,filling,lunch"),
                ("Egg Fried Rice Bowl", "Wok-tossed basmati rice with double egg & pepper", "Indo-Chinese", "dinner", 89, 120, False, True, 590, "protein,dinner,spicy"),
                ("Midnight Filter Coffee & Bun", "Hot filter coffee with butter bun maska", "Beverages", "late_night", 42, 60, True, True, 260, "late-night,study,coffee"),
            ],
        },
        {
            "owner_id": partner_1.id,
            "college_id": iit_m.id,
            "name": "Hostel Bowls & Wraps",
            "cuisine": "North Indian, Wraps",
            "description": "High-protein bowls, parathas, and study-night rolls under ₹149.",
            "address": "Velachery Main Rd, Chennai",
            "distance_km": 1.1,
            "avg_prep_mins": 18,
            "delivery_fee": 12.0,
            "rating": 4.4,
            "total_ratings": 288,
            "delivers_late_night": True,
            "menu": [
                ("Aloo Paratha + Curd", "2 stuffed tandoori parathas with mint curd", "North Indian", "breakfast", 69, 95, True, True, 490, "breakfast,filling"),
                ("Rajma Chawal Pocket Bowl", "Homestyle Punjabi rajma over jeera rice", "Rice Bowls", "lunch", 75, 110, True, True, 520, "budget,comfort,protein"),
                ("Paneer Tikka Roll", "Char-grilled paneer wrapped in flaky paratha", "Wraps", "snacks", 94, 130, True, True, 480, "snack,paneer,roll"),
                ("Chicken Keema Rice Box", "Spiced minced chicken curry with steamed rice", "Rice Bowls", "dinner", 129, 170, False, True, 640, "non-veg,protein,dinner"),
                ("Double Egg Bhurji Roll", "Street-style spiced egg bhurji wrap", "Wraps", "late_night", 65, 90, False, True, 430, "late-night,egg,budget"),
                ("Dal Khichdi Comfort Bowl", "Ghee tadka moong dal khichdi", "Rice Bowls", "dinner", 79, 105, True, True, 450, "light,comfort,veg"),
            ],
        },
        {
            "owner_id": None,
            "college_id": iit_m.id,
            "name": "Madras Biryani & Grill",
            "cuisine": "Biryani, Mughlai",
            "description": "Value biryani buckets & group combos for hostel squad nights.",
            "address": "Taramani Link Rd, Chennai",
            "distance_km": 1.5,
            "avg_prep_mins": 22,
            "delivery_fee": 15.0,
            "rating": 4.5,
            "total_ratings": 530,
            "delivers_late_night": False,
            "menu": [
                ("Veg Biryani Mini Bucket", "Fragrant seeraga samba veg biryani + raita", "Biryani", "lunch", 99, 140, True, True, 580, "biryani,veg,value"),
                ("Chicken Biryani Student Box", "Classic dum chicken biryani with salna & egg", "Biryani", "dinner", 139, 190, False, True, 720, "biryani,popular,non-veg"),
                ("Kushka + Chicken 65 (4 pcs)", "Aromatic plain biryani paired with crispy 65", "Combos", "dinner", 145, 195, False, True, 690, "combo,spicy"),
                ("Gobi 65 Dry Snack", "Crispy cauliflower florets tossed in curry leaf masala", "Snacks", "snacks", 74, 100, True, True, 340, "snack,crispy,veg"),
            ],
        },
        {
            "owner_id": partner_2.id,
            "college_id": nit_t.id,
            "name": "Trichy Mess & More",
            "cuisine": "South Indian, Combos",
            "description": "Affordable daily meals and tiffin combos right outside NITT.",
            "address": "Thuvakudi Main Rd, Trichy",
            "distance_km": 0.7,
            "avg_prep_mins": 15,
            "delivery_fee": 10.0,
            "rating": 4.5,
            "total_ratings": 195,
            "delivers_late_night": True,
            "menu": [
                ("Podi Idli (4 pcs)", "Mini idlis tossed in sesame oil & gunpowder", "South Indian", "breakfast", 48, 65, True, True, 310, "budget,breakfast"),
                ("Parotta + Salna (2 pcs)", "Flaky Malabar parottas with veg salna", "South Indian", "dinner", 55, 75, True, True, 490, "budget,dinner"),
                ("Chicken Kothu Parotta", "Shredded parotta griddled with egg & chicken gravy", "South Indian", "dinner", 119, 155, False, True, 670, "popular,non-veg"),
                ("Lemon Rice + Fryums", "Tangy temple-style lemon rice pack", "Rice Bowls", "lunch", 44, 60, True, True, 380, "under49,lunch"),
            ],
        },
        {
            "owner_id": None,
            "college_id": vit_v.id,
            "name": "Katpadi Night Canteen",
            "cuisine": "Fast Food, Rolls, Maggi",
            "description": "Exam-night Maggi, sandwiches & cold coffee delivered to hostels.",
            "address": "Katpadi College Rd, Vellore",
            "distance_km": 0.9,
            "avg_prep_mins": 16,
            "delivery_fee": 12.0,
            "rating": 4.3,
            "total_ratings": 310,
            "delivers_late_night": True,
            "menu": [
                ("Cheese Masala Maggi", "Classic campus Maggi loaded with cheddar & veggies", "Snacks", "late_night", 49, 70, True, True, 390, "late-night,maggi,budget"),
                ("Peri Peri Fries + Cold Coffee", "Crispy fries paired with thick cold coffee", "Combos", "snacks", 98, 135, True, True, 510, "combo,study"),
                ("Grilled Chicken Sandwich", "Toasted 3-layer club sandwich", "Snacks", "lunch", 95, 130, False, True, 460, "protein,lunch"),
                ("Veg Hakka Noodles Box", "Street-style stir-fried noodles", "Indo-Chinese", "dinner", 89, 120, True, True, 530, "dinner,veg"),
            ],
        },
    ]

    all_restaurants: list[Restaurant] = []
    all_items: list[MenuItem] = []

    for r_spec in restaurants_data:
        rest = Restaurant(
            owner_id=r_spec["owner_id"],
            college_id=r_spec["college_id"],
            name=r_spec["name"],
            cuisine=r_spec["cuisine"],
            description=r_spec["description"],
            address=r_spec["address"],
            distance_km=r_spec["distance_km"],
            avg_prep_mins=r_spec["avg_prep_mins"],
            delivery_fee=r_spec["delivery_fee"],
            rating=r_spec["rating"],
            total_ratings=r_spec["total_ratings"],
            is_open=True,
            participates_group_discount=True,
            delivers_late_night=r_spec["delivers_late_night"],
        )
        db.add(rest)
        db.flush()
        all_restaurants.append(rest)

        for idx, m in enumerate(r_spec["menu"]):
            mi = MenuItem(
                restaurant_id=rest.id,
                name=m[0],
                description=m[1],
                category=m[2],
                meal_slot=m[3],
                price=float(m[4]),
                original_price=float(m[5]),
                is_veg=m[6],
                is_available=True,
                is_student_special=m[7],
                calories=m[8],
                tags=m[9],
                order_count=random.randint(35, 180) + (10 - idx) * 5,
            )
            db.add(mi)
            db.flush()
            all_items.append(mi)

    # 4. Surplus Food Reduction Listings
    surplus_specs = [
        (all_restaurants[0].id, all_items[3].id, "End-of-Lunch Student Veg Thali Surplus (Fresh)", 135.0, 55.0, 8, 3),
        (all_restaurants[1].id, all_items[7].id, "Surplus Rajma Chawal Boxes (Batch 2PM)", 110.0, 45.0, 6, 2),
        (all_restaurants[2].id, all_items[12].id, "Evening Veg Biryani Saver Pack", 140.0, 65.0, 5, 4),
        (all_restaurants[3].id, all_items[17].id, "NITT Mess Surplus Parotta Combo", 75.0, 35.0, 10, 3),
    ]
    for rid, mid, title, op, dp, qty, hrs in surplus_specs:
        db.add(
            SurplusItem(
                restaurant_id=rid,
                menu_item_id=mid,
                title=title,
                original_price=op,
                discounted_price=dp,
                quantity_available=qty,
                expires_at=now + timedelta(hours=hrs),
                safety_checked=True,
                safety_notes="Packed warm at 65°C, FSSAI campus surplus verified",
            )
        )

    # 5. Student Coupons
    coupons = [
        Coupon(
            code="CAMPUS25",
            title="Verified Student 25% Off",
            description="25% off up to ₹50 on orders above ₹99 for verified students.",
            discount_type="percent",
            discount_value=25,
            min_order_amount=99,
            max_discount=50,
            promo_tag="STUDENT",
            points_cost=0,
            expires_at=now + timedelta(days=90),
        ),
        Coupon(
            code="EXAMNIGHT",
            title="Exam Week Late-Night Saver",
            description="Flat ₹30 off on study-hour orders above ₹119.",
            discount_type="flat",
            discount_value=30,
            min_order_amount=119,
            max_discount=30,
            promo_tag="EXAM SPECIAL",
            points_cost=0,
            expires_at=now + timedelta(days=45),
        ),
        Coupon(
            code="HOSTELFREE",
            title="Zero-Fee Hostel Drop",
            description="Flat ₹15 off covering campus delivery fee on orders ₹79+.",
            discount_type="flat",
            discount_value=15,
            min_order_amount=79,
            max_discount=15,
            promo_tag="FREE DELIVERY",
            points_cost=100,
            expires_at=now + timedelta(days=60),
        ),
        Coupon(
            code="IITMFEST",
            title="Saarang / Shaastra Campus Fest",
            description="20% off up to ₹60 exclusively for IIT Madras students.",
            discount_type="percent",
            discount_value=20,
            min_order_amount=129,
            max_discount=60,
            college_id=iit_m.id,
            promo_tag="CAMPUS FEST",
            points_cost=0,
            expires_at=now + timedelta(days=30),
        ),
    ]
    db.add_all(coupons)

    # 6. Weekly Challenges & Progress
    ch1 = WeeklyChallenge(
        title="Budget Foodie Streak",
        description="Complete 3 orders under ₹100 this week to earn 150 bonus points.",
        target_orders=3,
        reward_points=150,
        badge_name="Smart Saver",
    )
    ch2 = WeeklyChallenge(
        title="Squad Feast Captain",
        description="Join or host 2 group orders with hostel friends.",
        target_orders=2,
        reward_points=250,
        badge_name="Group Legend",
    )
    db.add_all([ch1, ch2])
    db.flush()

    db.add(ChallengeProgress(user_id=student_1.id, challenge_id=ch1.id, completed_orders=2))
    db.add(ChallengeProgress(user_id=student_1.id, challenge_id=ch2.id, completed_orders=1))

    # 7. Historical Orders (past 14 days for AI Demand Forecast & Analytics)
    rng = random.Random(42)
    iitm_items = [m for m in all_items if m.restaurant_id in (all_restaurants[0].id, all_restaurants[1].id, all_restaurants[2].id)]
    for day_offset in range(14, 0, -1):
        orders_per_day = rng.randint(4, 8)
        for j in range(orders_per_day):
            hour = rng.choice([8, 9, 12, 13, 17, 20, 21, 23])
            order_time = (now - timedelta(days=day_offset)).replace(
                hour=hour, minute=rng.randint(0, 55), second=0, microsecond=0
            )
            chosen_item = rng.choice(iitm_items)
            qty = rng.choice([1, 1, 2])
            subtotal = chosen_item.price * qty
            delivery_fee = 10.0
            order = Order(
                order_code=f"SCC-{1000 + day_offset * 10 + j}",
                user_id=student_1.id if j % 2 == 0 else student_2.id,
                restaurant_id=chosen_item.restaurant_id,
                college_id=iit_m.id,
                pickup_point_id=rng.choice(pickups[iit_m.id]).id,
                delivery_partner_id=delivery_1.id,
                order_type="group" if j % 4 == 0 else "individual",
                status="delivered",
                subtotal=subtotal,
                discount_amount=round(subtotal * 0.1, 2) if j % 4 == 0 else 0.0,
                delivery_fee=delivery_fee,
                total_amount=round(subtotal + delivery_fee - (subtotal * 0.1 if j % 4 == 0 else 0.0), 2),
                qr_token=f"QR-{uuid.uuid4().hex[:10].upper()}",
                qr_verified=True,
                estimated_arrival_mins=20,
                created_at=order_time,
                updated_at=order_time + timedelta(minutes=22),
            )
            db.add(order)
            db.flush()
            db.add(
                OrderItem(
                    order_id=order.id,
                    menu_item_id=chosen_item.id,
                    item_name=chosen_item.name,
                    quantity=qty,
                    unit_price=chosen_item.price,
                    total_price=subtotal,
                    ordered_by_user_id=order.user_id,
                )
            )

    # Active Order for Delivery & Tracking Demo
    active_order = Order(
        order_code="SCC-LIVE01",
        user_id=student_1.id,
        restaurant_id=all_restaurants[0].id,
        college_id=iit_m.id,
        pickup_point_id=pickups[iit_m.id][0].id,
        delivery_partner_id=delivery_1.id,
        order_type="individual",
        status="out_for_delivery",
        subtotal=138.0,
        discount_amount=20.0,
        delivery_fee=10.0,
        total_amount=128.0,
        coupon_code="CAMPUS25",
        qr_token="QR-GANGA-LIVE01",
        qr_verified=False,
        estimated_arrival_mins=12,
        notes="Call on arrival at Ganga Hostel Gate",
        created_at=now - timedelta(minutes=14),
    )
    db.add(active_order)
    db.flush()
    db.add(
        OrderItem(
            order_id=active_order.id,
            menu_item_id=all_items[3].id,
            item_name=all_items[3].name,
            quantity=1,
            unit_price=95.0,
            total_price=95.0,
            ordered_by_user_id=student_1.id,
        )
    )
    db.add(
        OrderItem(
            order_id=active_order.id,
            menu_item_id=all_items[5].id,
            item_name=all_items[5].name,
            quantity=1,
            unit_price=42.0,
            total_price=42.0,
            ordered_by_user_id=student_1.id,
        )
    )

    # 8. Active Sample Group Order (Invite Code: HOSTEL5)
    grp = GroupOrder(
        invite_code="HOSTEL5",
        title="Ganga Wing 2 Study Night Dinner",
        host_user_id=student_1.id,
        restaurant_id=all_restaurants[0].id,
        college_id=iit_m.id,
        pickup_point_id=pickups[iit_m.id][0].id,
        status="open",
        discount_percent=5.0,
        total_amount=184.7,
        expires_at=now + timedelta(hours=3),
    )
    db.add(grp)
    db.flush()

    db.add_all(
        [
            GroupOrderCartItem(
                group_order_id=grp.id,
                user_id=student_1.id,
                menu_item_id=all_items[4].id,
                quantity=1,
                unit_price=89.0,
            ),
            GroupOrderCartItem(
                group_order_id=grp.id,
                user_id=student_2.id,
                menu_item_id=all_items[3].id,
                quantity=1,
                unit_price=95.0,
            ),
            GroupOrderMember(
                group_order_id=grp.id,
                user_id=student_1.id,
                share_amount=89.55,
                payment_status="paid",
            ),
            GroupOrderMember(
                group_order_id=grp.id,
                user_id=student_2.id,
                share_amount=95.25,
                payment_status="pending",
            ),
        ]
    )

    # 9. Reviews, Community Posts, Loyalty History, Sample Complaint
    db.add_all(
        [
            Review(
                user_id=student_1.id,
                restaurant_id=all_restaurants[0].id,
                rating=5,
                comment="Best ₹95 thali near IITM! Super fast drop at Ganga Gate.",
                recommended_dish="Student Veg Thali",
            ),
            Review(
                user_id=student_2.id,
                restaurant_id=all_restaurants[1].id,
                rating=4,
                comment="Rajma Chawal bowl is super filling for ₹75.",
                recommended_dish="Rajma Chawal Pocket Bowl",
            ),
        ]
    )
    db.add_all(
        [
            CommunityPost(
                user_id=student_2.id,
                college_id=iit_m.id,
                title="55% Off Surplus Thalis Live Now!",
                content="Campus Tiffin Express just listed 8 surplus veg thalis at ₹55 for 2 PM batch. Grab before they sell out!",
                category="deal_alert",
                likes_count=24,
            ),
            CommunityPost(
                user_id=student_1.id,
                college_id=iit_m.id,
                title="End-Sem Study Night Group Order at 11 PM",
                content="Anyone in Ganga/Jamuna hostels wanting filter coffee & egg rolls, join code HOSTEL5 for 10%+ group discount!",
                category="campus_event",
                likes_count=17,
            ),
        ]
    )
    db.add_all(
        [
            LoyaltyTransaction(
                user_id=student_1.id,
                points=200,
                tx_type="earn",
                description="Welcome bonus + verified student badge",
            ),
            LoyaltyTransaction(
                user_id=student_1.id,
                points=220,
                tx_type="earn",
                description="Completed 4 campus orders & group order bonus",
            ),
        ]
    )
    db.add(
        Complaint(
            user_id=student_2.id,
            order_id=None,
            subject="Delay at Himalaya Food Court Pickup",
            description="Delivery arrived 10 mins after estimated slot during rain.",
            status="in_review",
            resolution_notes="Checking rider route timing with campus gate team.",
        )
    )

    db.commit()
    _seed_rbac_and_extensions(db)
