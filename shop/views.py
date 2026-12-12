from django.shortcuts import get_object_or_404, redirect, render
from .models import Product, Category, Wishlist, Review, Address, CustomerProfile
from .models import Order, OrderItem, Payment, Review
from decimal import Decimal
import pandas as pd
from django.db.models import Count
from django.db.models import Q
from django.contrib import messages
from django.contrib.auth import authenticate, logout as auth_logout
from django.contrib.auth.decorators import login_required
import random
from datetime import datetime, timedelta
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings
import razorpay
from django.http import JsonResponse
from django.views.decorators.http import require_POST

# HOME

def home(request):
    products = Product.objects.filter(
        available=True
    )[:6]
    return render(
        request,
        'home.html',
        {
            'products': products
        }
    )

# LOGIN

def login(request):
    from django.contrib.auth import authenticate, login as auth_login
    from django.contrib.auth.models import User
    if request.method == 'POST':
        email = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')
        user = authenticate(request, username=email, password=password)
        if user is None:
            try:
                u = User.objects.get(email__iexact=email)
                user = authenticate(request, username=u.username, password=password)
            except User.DoesNotExist:
                user = None
        if user is not None:
            auth_login(request, user)
            return redirect('home')
        return render(request, 'login.html', {
            'error': 'Invalid email or password.'
        })
    return render(request, 'login.html')


# LOGOUT

def logout_view(request):
    auth_logout(request)
    return redirect('home')

# REGISTER

def register(request):
    from django.contrib.auth.models import User
    from django.contrib.auth import login as auth_login
    from .models import CustomerProfile
    if request.method == 'POST':
        action = request.POST.get('action', 'send_otp')

        # ==========================================

        # SEND OTP

        # ==========================================
        if action == 'send_otp':
            full_name = request.POST.get('full_name', '').strip()
            email = request.POST.get('email', '').strip().lower()
            phone = request.POST.get('phone', '').strip()
            password = request.POST.get('password', '')
            confirm_password = request.POST.get('confirm_password', '')
            # Basic validation
            if not full_name or not email or not phone or not password:
                return render(request, 'register.html', {
                    'error': 'Please fill all required fields.',
                    'full_name': full_name,
                    'email': email,
                    'phone': phone,
                    'show_otp': False,
                })
            if password != confirm_password:
                return render(request, 'register.html', {
                    'error': 'Passwords do not match.',
                    'full_name': full_name,
                    'email': email,
                    'phone': phone,
                })
            if len(password) < 8:
                return render(request, 'register.html', {
                    'error': 'Password must be at least 8 characters long.',
                    'full_name': full_name,
                    'email': email,
                    'phone': phone,
                })
            if User.objects.filter(username=email).exists() or \
               User.objects.filter(email=email).exists():
                return render(request, 'register.html', {
                    'error': 'An account with this email already exists.',
                    'full_name': full_name,
                    'email': email,
                    'phone': phone,
                })
            # Generate 6 digit OTP
            otp = str(random.randint(100000, 999999))
            # Store registration data temporarily in session
            request.session['register_data'] = {
                'full_name': full_name,
                'email': email,
                'phone': phone,
                'password': password,
            }
            request.session['register_otp'] = otp
            request.session['register_otp_created'] = timezone.now().isoformat()
            request.session.modified = True
            # Send OTP email
            try:
                send_mail(
                    'CakeStory Email Verification OTP',
                    f'''
Hello {full_name},
Your CakeStory verification OTP is:
{otp}
This OTP is valid for 5 minutes.
If you did not request this, please ignore this email.
Regards,
CakeStory
''',
                    settings.EMAIL_HOST_USER,
                    [email],
                    fail_silently=False,
                )
            except Exception:
                # Remove temporary registration data
                request.session.pop('register_data', None)
                request.session.pop('register_otp', None)
                request.session.pop('register_otp_created', None)
                return render(request, 'register.html', {
                    'error': 'Unable to send OTP. Please try again later.',
                    'full_name': full_name,
                    'email': email,
                    'phone': phone,
                })
            return render(request, 'register.html', {
                'show_otp': True,
                'otp_sent': True,
                'email': email,
                'full_name': full_name,
                'phone': phone,
            })
        #=========================================

        # RESEND OTP
        #=========================================
        elif action == 'resend_otp':
            register_data = request.session.get('register_data')
            if not register_data:
                return render(request, 'register.html', {
                    'error': 'Session expired. Please start the registration process again.',
                })
            email = register_data['email']
            full_name = register_data['full_name']
            phone = register_data['phone']
            # Generate new OTP
            otp = str(random.randint(100000, 999999))
            request.session['register_otp'] = otp
            request.session['register_otp_created'] = (timezone.now().isoformat())
            request.session.modified = True
            try:
                send_mail(
                    'CakeStory Email Verification OTP - Resend',
                    f'''Hello {full_name},
Your CakeStory verification OTP is:
{otp}
This OTP is valid for 5 minutes.
If you did not request this, please ignore this email.
Regards,
CakeStory
''',
                    settings.EMAIL_HOST_USER,
                    [email],
                    fail_silently=False,
                )
            except Exception:
                return render(request, 'register.html', {
                    'error': 'Unable to send OTP. Please try again later.',
                    'full_name': full_name,
                    'email': email,
                    'phone': phone,
                })
            return render(request, 'register.html', {
                'show_otp': True,
                'otp_sent': True,
                'email': email,
                'full_name': full_name,
                'phone': phone,
                'success': 'A new OTP has been sent to your email address.',
            })

        # ==========================================

        # VERIFY OTP

        # ==========================================
        elif action == 'verify_otp':
            entered_otp = request.POST.get('otp', '').strip()
            saved_otp = request.session.get('register_otp')
            created_at = request.session.get('register_otp_created')
            register_data = request.session.get('register_data')
            if not saved_otp or not created_at or not register_data:
                return render(request, 'register.html', {
                    'error': 'OTP session expired. Please request a new OTP.',
                    'show_otp': False,
                })
            # Check OTP expiry
            try:
                created_time = timezone.datetime.fromisoformat(created_at)
                if timezone.is_naive(created_time):
                    created_time = timezone.make_aware(created_time)
            except (ValueError, TypeError):
                request.session.pop('register_otp', None)
                request.session.pop('register_otp_created', None)
                request.session.pop('register_data', None)
                return render(request, 'register.html', {
                    'error': 'OTP expired. Please request a new OTP.',
                })
            if timezone.now() - created_time > timedelta(minutes=5):
                request.session.pop('register_otp', None)
                request.session.pop('register_otp_created', None)
                return render(request, 'register.html', {
                    'error': 'OTP has expired. Please request a new OTP.',
                })
            # Verify OTP
            if entered_otp != saved_otp:
                return render(request, 'register.html', {
                    'error': 'Invalid OTP. Please check your email and try again.',
                    'show_otp': True,
                    'email': register_data['email'],
                    'full_name': register_data['full_name'],
                    'phone': register_data['phone'],
                })
            # Create account ONLY after successful OTP verification
            name_parts = register_data['full_name'].split(' ', 1)
            first_name = name_parts[0]
            last_name = name_parts[1] if len(name_parts) > 1 else ''
            user = User.objects.create_user(
                username=register_data['email'],
                email=register_data['email'],
                password=register_data['password'],
                first_name=first_name,
                last_name=last_name
            )
            CustomerProfile.objects.create(
                user=user,
                phone=register_data['phone']
            )
            # Clear OTP/session data
            request.session.pop('register_otp', None)
            request.session.pop('register_otp_created', None)
            request.session.pop('register_data', None)
            # Login after successful registration
            auth_login(request, user)
            return redirect('home')
    return render(request, 'register.html')

# ABOUT

def about(request):
    return render(
        request,
        'about.html'
    )

# CATEGORIES

def categories(request):
    return render(
        request,
        'categories.html'
    )

# CONTACT

def contact(request):
    return render(
        request,
        'contact.html'
    )

# CART COUNT CONTEXT

def cart_count(request):
    cart = request.session.get('cart', {})
    return {
        'cart_count': sum(cart.values())
    }

# CART

def cart(request):
    cart_items = request.session.get('cart', {})
    products = Product.objects.filter(
        id__in=cart_items.keys(),
        available=True
    )
    cart_products = []
    for product in products:
        quantity = cart_items.get(
            str(product.id),
            0
        )
        cart_products.append(
            {
                'product': product,
                'quantity': quantity,
                'subtotal': product.price * quantity
            }
        )
    total_items = sum(
        item['quantity']
        for item in cart_products
    )
    subtotal = sum(
        item['subtotal']
        for item in cart_products
    )
    delivery_charge = 99
    packaging_charge = 49
    total = (
        subtotal
        + delivery_charge
        + packaging_charge
    )
    return render(
        request,
        'cart.html',
        {
            'cart_products': cart_products,
            'total': total,
            'subtotal': subtotal,
            'delivery_charge': delivery_charge,
            'packaging_charge': packaging_charge,
            'total_items': total_items
        }
    )

# ADD TO CART

def add_to_cart(request, product_id):
    cart = request.session.get(
        'cart',
        {}
    )
    product_id = str(product_id)
    cart[product_id] = (
        cart.get(product_id, 0) + 1
    )
    request.session['cart'] = cart
    request.session.modified = True
    return redirect(
        request.META.get(
            'HTTP_REFERER',
            'home'
        )
    )

# INCREASE CART

def increase_cart(request, product_id):
    cart = request.session.get(
        'cart',
        {}
    )
    product_id = str(product_id)
    if product_id in cart:
        cart[product_id] += 1
    request.session['cart'] = cart
    request.session.modified = True
    return redirect('cart')

# DECREASE CART

def decrease_cart(request, product_id):
    cart = request.session.get(
        'cart',
        {}
    )
    product_id = str(product_id)
    if product_id in cart:
        if cart[product_id] > 1:
            cart[product_id] -= 1
        else:
            del cart[product_id]
    request.session['cart'] = cart
    request.session.modified = True
    return redirect('cart')

# REMOVE FROM CART

def remove_from_cart(request, product_id):
    cart = request.session.get(
        'cart',
        {}
    )
    product_id = str(product_id)
    if product_id in cart:
        del cart[product_id]
    request.session['cart'] = cart
    request.session.modified = True
    return redirect('cart')

# CHECKOUT

def checkout(request):
    cart_items = request.session.get('cart', {})
    if not cart_items:
        return redirect('cart')
    products = Product.objects.filter(
        id__in=cart_items.keys(),
        available=True
    )
    cart_products = []
    subtotal = Decimal('0.00')
    for product in products:
        quantity = int(cart_items.get(str(product.id), 0))
        if quantity <= 0:
            continue
        item_subtotal = product.price * quantity
        subtotal += item_subtotal
        cart_products.append({
            'product': product,
            'quantity': quantity,
            'subtotal': item_subtotal,
        })
    if not cart_products:
        return redirect('cart')
    delivery_charge = Decimal('99.00')
    packaging_charge = Decimal('49.00')
    total = subtotal + delivery_charge + packaging_charge
    context = {
        'cart_products': cart_products,
        'subtotal': subtotal,
        'delivery_charge': delivery_charge,
        'packaging_charge': packaging_charge,
        'total': total,
        'razorpay_key_id': settings.RAZORPAY_KEY_ID,
    }
    if request.method == 'POST':
        customer_name = request.POST.get(
            'customer_name', ''
        ).strip()
        phone = request.POST.get('phone', '').strip()
        address = request.POST.get('address', '').strip()
        city = request.POST.get('city', '').strip()
        pincode = request.POST.get('pincode', '').strip()
        payment_method = request.POST.get('payment_method')
        gift_message = request.POST.get('gift_message', '').strip()
        if not all([
            customer_name, phone, address, city, pincode
        ]):
            context['checkout_error'] = (
                'Please complete all required delivery fields.'
            )
            return render(request, 'checkout.html', context)
        if payment_method not in ['cod', 'online']:
            context['checkout_error'] = 'Invalid payment method.'
            return render(request, 'checkout.html', context)
        if payment_method == 'online' and not (
            settings.RAZORPAY_KEY_ID
            and settings.RAZORPAY_KEY_SECRET
        ):
            context['checkout_error'] = (
                'Online payment is not configured.'
            )
            return render(request, 'checkout.html', context)
        new_order = Order.objects.create(
            user=(
                request.user
                if request.user.is_authenticated
                else None
            ),
            customer_name=customer_name,
            phone=phone,
            address=address,
            city=city,
            pincode=pincode,
            payment_method=payment_method,
            gift_message=gift_message,
            subtotal=subtotal,
            delivery_charge=delivery_charge,
            packaging_charge=packaging_charge,
            total=total,
            status=(
                'pending' if payment_method == 'online'
                else 'processing'
            ),
        )
        for item in cart_products:
            OrderItem.objects.create(
                order=new_order,
                product=item['product'],
                product_name=item['product'].name,
                price=item['product'].price,
                quantity=item['quantity'],
                subtotal=item['subtotal'],
            )
        if payment_method == 'cod':
            request.session['cart'] = {}
            request.session.modified = True
            return redirect('order')
        try:
            client = razorpay.Client(
                auth=(
                    settings.RAZORPAY_KEY_ID,
                    settings.RAZORPAY_KEY_SECRET,
                )
            )
            razorpay_order = client.order.create({
                'amount': int(total * 100),
                'currency': 'INR',
                'receipt': f'cake-order-{new_order.id}',
                'payment_capture': 1,
            })
            Payment.objects.create(
                order=new_order,
                razorpay_order_id=razorpay_order['id'],
                amount=total,
                status='created',
            )
            request.session['pending_payment_order_id'] = new_order.id
            context.update({
                'razorpay_order_id': razorpay_order['id'],
                'pending_order_id': new_order.id,
                'customer_name': customer_name,
                'phone': phone,
                'checkout_address': address,
                'city': city,
                'pincode': pincode,
                'gift_message': gift_message,
                'payment_amount': int(total * 100),
            })
            return render(request, 'checkout.html', context)
        except Exception:
            new_order.status = 'cancelled'
            new_order.save(update_fields=['status'])
            context['checkout_error'] = (
                'Could not start online payment. Please try again.'
            )
            return render(request, 'checkout.html', context)
    return render(request, 'checkout.html', context)

#RAZORPAY PAYMENT VERIFICATION
@require_POST

def verify_razorpay_payment(request):
    order_id = request.session.get('pending_payment_order_id')
    if not order_id:
        return JsonResponse({
            'success': False,
            'message': 'No pending payment found.',
        }, status=400)
    try:
        payment_record = Payment.objects.select_related(
            'order'
        ).get(
            order_id=order_id,
            status='created',
        )
        razorpay_order_id = request.POST.get(
            'razorpay_order_id', ''
        )
        razorpay_payment_id = request.POST.get(
            'razorpay_payment_id', ''
        )
        razorpay_signature = request.POST.get(
            'razorpay_signature', ''
        )
        if razorpay_order_id != payment_record.razorpay_order_id:
            return JsonResponse({
                'success': False,
                'message': 'Payment order mismatch.',
            }, status=400)
        client = razorpay.Client(
            auth=(
                settings.RAZORPAY_KEY_ID,
                settings.RAZORPAY_KEY_SECRET,
            )
        )
        client.utility.verify_payment_signature({
            'razorpay_order_id': razorpay_order_id,
            'razorpay_payment_id': razorpay_payment_id,
            'razorpay_signature': razorpay_signature,
        })
        # Confirm the payment status directly with Razorpay.
        gateway_payment = client.payment.fetch(
            razorpay_payment_id
        )
        if (
            gateway_payment.get('order_id') != razorpay_order_id
            or gateway_payment.get('status') != 'captured'
            or int(gateway_payment.get('amount', 0))
                != int(payment_record.amount * 100)
            or gateway_payment.get('currency') != 'INR'
        ):
            return JsonResponse({
                'success': False,
                'message': (
                    'Payment is not captured or details do not match.'
                ),
            }, status=400)
        payment_record.razorpay_payment_id = razorpay_payment_id
        payment_record.razorpay_signature = razorpay_signature
        payment_record.status = 'paid'
        payment_record.save()
        order = payment_record.order
        order.status = 'processing'
        order.save(update_fields=['status'])
        request.session['cart'] = {}
        request.session.modified = True
        request.session.pop('pending_payment_order_id', None)
        return JsonResponse({
            'success': True,
            'redirect_url': '/order/',
        })
    except Payment.DoesNotExist:
        return JsonResponse({
            'success': False,
            'message': 'Payment record not found or already processed.',
        }, status=400)
    except razorpay.errors.SignatureVerificationError:
        return JsonResponse({
            'success': False,
            'message': 'Payment signature verification failed.',
        }, status=400)
    except Exception:
        return JsonResponse({
            'success': False,
            'message': (
                'Could not verify payment. Please contact support '
                'before retrying.'
            ),
        }, status=400)

# ORDERS
@login_required(login_url='login')

def order(request):
    from .models import Order
    from django.core.paginator import Paginator
    orders = Order.objects.filter(
        user=request.user
    ).order_by('-created_at')
    status_filter = request.GET.get(
        'status'
    )
    search_query = (
        request.GET.get('search')
        or ''
    ).strip()
    # Status filter
    if status_filter in [
        'processing',
        'shipped',
        'delivered',
        'cancelled'
    ]:
        orders = orders.filter(
            status=status_filter
        )
    # Search filter
    if search_query:
        orders = orders.filter(
            Q(id__icontains=search_query)
            |
            Q(
                items__product_name__icontains=
                search_query
            )
        ).distinct()
    # Summary counts
    total_orders = Order.objects.filter(
        user=request.user
    ).count()
    delivered_orders = Order.objects.filter(
        user=request.user,
        status='delivered'
    ).count()
    processing_orders = Order.objects.filter(
        user=request.user,
        status='processing'
    ).count()
    shipped_orders = Order.objects.filter(
        user=request.user,
        status='shipped'
    ).count()
    cancelled_orders = Order.objects.filter(
        user=request.user,
        status='cancelled'
    ).count()
    # Pagination
    paginator = Paginator(
        orders,
        5
    )
    page_number = request.GET.get(
        'page'
    )
    page_obj = paginator.get_page(
        page_number
    )
    return render(
        request,
        'order.html',
        {
            'orders': page_obj,
            'page_obj': page_obj,
            'paginator': paginator,
            'total_orders': total_orders,
            'delivered_orders': delivered_orders,
            'processing_orders': processing_orders,
            'shipped_orders': shipped_orders,
            'cancelled_orders': cancelled_orders,
            'status_filter': status_filter,
            'search_query': search_query,
        }
    )

# CANCEL ORDER
@login_required(login_url='login')

def cancel_order(request, order_id):
    from .models import Order
    order = get_object_or_404(
        Order,
        id=order_id,
        user=request.user
    )
    if (
        request.method == 'POST'
        and order.status == 'processing'
    ):
        order.status = 'cancelled'
        order.save()
    return redirect(
        'order_detail',
        order_id=order.id
    )

# BUY AGAIN
@login_required(login_url='login')

def buy_again(request, order_id):
    from .models import Order
    order = get_object_or_404(
        Order,
        id=order_id,
        user=request.user
    )
    cart = request.session.get(
        'cart',
        {}
    )
    for item in order.items.all():
        if (
            item.product
            and item.product.available
        ):
            product_id = str(
                item.product.id
            )
            cart[product_id] = (
                cart.get(
                    product_id,
                    0
                )
                + item.quantity
            )
    request.session['cart'] = cart
    request.session.modified = True
    return redirect('cart')

#REVIEWS
@login_required

def reviews(request):
    if request.method == 'POST':
        order_id = request.POST.get('order_id')
        product_id = request.POST.get('product_id')
        rating = request.POST.get('rating')
        comment = request.POST.get('comment', '').strip()
        order = get_object_or_404(
            Order,
            id=order_id,
            user=request.user,
            status='delivered'
        )
        product = get_object_or_404(
            Product,
            id=product_id,
            orderitem__order=order
        )
        try:
            rating = int(rating)
        except (TypeError, ValueError):
            messages.error(request, 'Please select a valid rating.')
            return redirect('reviews')
        if rating < 1 or rating > 5:
            messages.error(request, 'Rating must be between 1 and 5.')
            return redirect('reviews')
        Review.objects.update_or_create(
            user=request.user,
            product=product,
            defaults={
                'rating': rating,
                'comment': comment,
            }
        )
        messages.success(request, 'Your review has been saved!')
        return redirect('reviews')
    user_reviews = Review.objects.filter(
        user=request.user
    ).select_related('product').order_by('-created_at')
    delivered_orders = Order.objects.filter(
        user=request.user,
        status='delivered'
    ).prefetch_related('items__product').order_by('-created_at')
    return render(request, 'reviews.html', {
        'reviews': user_reviews,
        'delivered_orders': delivered_orders,
    })
    user_reviews = Review.objects.filter(user=request.user).order_by('-created_at')
    return render(request, 'reviews.html', {
        'reviews': user_reviews,
    })

# ORDER DETAIL
@login_required(login_url='login')

def order_detail(request, order_id):
    from .models import Order
    order = get_object_or_404(
        Order,
        id=order_id,
        user=request.user
    )
    return render(
        request,
        'order-detail.html',
        {
            'order': order
        }
    )

# WISHLIST HELPER

def get_wishlist_product_ids(request, products):
    wishlist_product_ids = set()
    if request.user.is_authenticated:
        wishlist_product_ids = set(
            Wishlist.objects.filter(
                user=request.user,
                product__in=products
            ).values_list(
                'product_id',
                flat=True
            )
        )
    return wishlist_product_ids

# PHOTO CAKES

def photo_cake(request):
    products = Product.objects.filter(
        category__slug='photo-cakes',
        available=True
    )
    sort = request.GET.get(
        'sort'
    )
    if sort == 'price-low':
        products = products.order_by(
            'price'
        )
    elif sort == 'price-high':
        products = products.order_by(
            '-price'
        )
    elif sort == 'name':
        products = products.order_by(
            'name'
        )
    wishlist_product_ids = (
        get_wishlist_product_ids(
            request,
            products
        )
    )
    return render(
        request,
        'photo-cake.html',
        {
            'products': products,
            'wishlist_product_ids':
                wishlist_product_ids,
        }
    )

# VANILLA CAKES

def vanilla_cakes(request):
    products = Product.objects.filter(
        category__slug='vanilla-cakes',
        available=True
    )
    sort = request.GET.get(
        'sort'
    )
    if sort == 'price-low':
        products = products.order_by(
            'price'
        )
    elif sort == 'price-high':
        products = products.order_by(
            '-price'
        )
    elif sort == 'name':
        products = products.order_by(
            'name'
        )
    wishlist_product_ids = (
        get_wishlist_product_ids(
            request,
            products
        )
    )
    return render(
        request,
        'vanilla-cakes.html',
        {
            'products': products,
            'wishlist_product_ids':
                wishlist_product_ids,
        }
    )

# CHOCOLATE CAKES

def chocolate_cakes(request):
    products = Product.objects.filter(
        category__slug='chocolate-cakes',
        available=True
    )
    sort = request.GET.get(
        'sort'
    )
    if sort == 'price-low':
        products = products.order_by(
            'price'
        )
    elif sort == 'price-high':
        products = products.order_by(
            '-price'
        )
    elif sort == 'name':
        products = products.order_by(
            'name'
        )
    wishlist_product_ids = (
        get_wishlist_product_ids(
            request,
            products
        )
    )
    return render(
        request,
        'chocolate-cakes.html',
        {
            'products': products,
            'wishlist_product_ids':
                wishlist_product_ids,
        }
    )

# BIRTHDAY CAKES

def birthday_cakes(request):
    products = Product.objects.filter(
        category__slug='birthday-cakes',
        available=True
    )
    sort = request.GET.get(
        'sort'
    )
    if sort == 'price-low':
        products = products.order_by(
            'price'
        )
    elif sort == 'price-high':
        products = products.order_by(
            '-price'
        )
    elif sort == 'name':
        products = products.order_by(
            'name'
        )
    wishlist_product_ids = (
        get_wishlist_product_ids(
            request,
            products
        )
    )
    return render(
        request,
        'birthday-cakes.html',
        {
            'products': products,
            'wishlist_product_ids':
                wishlist_product_ids,
        }
    )

# ANNIVERSARY CAKES

def anniversary_cakes(request):
    products = Product.objects.filter(
        category__slug='anniversary-cakes',
        available=True
    )
    sort = request.GET.get(
        'sort'
    )
    if sort == 'price-low':
        products = products.order_by(
            'price'
        )
    elif sort == 'price-high':
        products = products.order_by(
            '-price'
        )
    elif sort == 'name':
        products = products.order_by(
            'name'
        )
    wishlist_product_ids = (
        get_wishlist_product_ids(
            request,
            products
        )
    )
    return render(
        request,
        'anniversary-cakes.html',
        {
            'products': products,
            'wishlist_product_ids':
                wishlist_product_ids,
        }
    )

# CUP CAKES

def cup_cakes(request):
    products = Product.objects.filter(
        category__slug='cup-cakes',
        available=True
    )
    sort = request.GET.get(
        'sort'
    )
    if sort == 'price-low':
        products = products.order_by(
            'price'
        )
    elif sort == 'price-high':
        products = products.order_by(
            '-price'
        )
    elif sort == 'name':
        products = products.order_by(
            'name'
        )
    wishlist_product_ids = (
        get_wishlist_product_ids(
            request,
            products
        )
    )
    return render(
        request,
        'cup-cakes.html',
        {
            'products': products,
            'wishlist_product_ids':
                wishlist_product_ids,
        }
    )

# PASTRIES

def pastries(request):
    products = Product.objects.filter(
        category__slug='pastries',
        available=True
    )
    sort = request.GET.get(
        'sort'
    )
    if sort == 'price-low':
        products = products.order_by(
            'price'
        )
    elif sort == 'price-high':
        products = products.order_by(
            '-price'
        )
    elif sort == 'name':
        products = products.order_by(
            'name'
        )
    wishlist_product_ids = (
        get_wishlist_product_ids(
            request,
            products
        )
    )
    return render(
        request,
        'pastries.html',
        {
            'products': products,
            'wishlist_product_ids':
                wishlist_product_ids,
        }
    )

# THEME CAKES

def theme_cake(request):
    products = Product.objects.filter(
        category__slug='theme-cakes',
        available=True
    )
    sort = request.GET.get(
        'sort'
    )
    if sort == 'price-low':
        products = products.order_by(
            'price'
        )
    elif sort == 'price-high':
        products = products.order_by(
            '-price'
        )
    elif sort == 'name':
        products = products.order_by(
            'name'
        )
    wishlist_product_ids = (
        get_wishlist_product_ids(
            request,
            products
        )
    )
    return render(
        request,
        'theme-cake.html',
        {
            'products': products,
            'wishlist_product_ids':
                wishlist_product_ids,
        }
    )

# PRIVACY

def privacy(request):
    return render(
        request,
        'privacy.html'
    )

# TERMS

def terms(request):
    return render(
        request,
        'terms.html'
    )

# FORGOT PASSWORD

def forgot_password(request):
    from django.contrib.auth.models import User
    if request.method == 'POST':
        action = request.POST.get(
            'action',
            'send_otp'
        )

        # =================================================

        # SEND OTP

        # =================================================
        if action == 'send_otp':
            email = request.POST.get(
                'email',
                ''
            ).strip().lower()
            if not email:
                return render(
                    request,
                    'forgot-password.html',
                    {
                        'error':
                            'Please enter your email address.'
                    }
                )
            # Find account
            user = User.objects.filter(
                email=email
            ).first()
            if not user:
                return render(
                    request,
                    'forgot-password.html',
                    {
                        'error':
                            'No account found with this email address.',
                        'email':
                            email
                    }
                )
            # Generate 6 digit OTP
            otp = str(
                random.randint(
                    100000,
                    999999
                )
            )
            # Store OTP information
            request.session[
                'forgot_password_email'
            ] = email
            request.session[
                'forgot_password_otp'
            ] = otp
            request.session[
                'forgot_password_otp_created'
            ] = timezone.now().isoformat()
            request.session.modified = True
            # Send OTP
            try:
                send_mail(
                    'CakeStory Password Reset OTP',
                    f'''
Hello,
Your CakeStory password reset OTP is:
{otp}
This OTP is valid for 5 minutes.
If you did not request a password reset,
please ignore this email.
Regards,
CakeStory
''',
                    settings.EMAIL_HOST_USER,
                    [email],
                    fail_silently=False,
                )
            except Exception:
                request.session.pop(
                    'forgot_password_email',
                    None
                )
                request.session.pop(
                    'forgot_password_otp',
                    None
                )
                request.session.pop(
                    'forgot_password_otp_created',
                    None
                )
                return render(
                    request,
                    'forgot-password.html',
                    {
                        'error':
                            'Unable to send OTP. Please try again later.',
                        'email':
                            email
                    }
                )
            return render(
                request,
                'forgot-password.html',
                {
                    'otp_sent':
                        True,
                    'email':
                        email
                }
            )

        # =================================================

        # RESEND OTP

        # =================================================
        elif action == 'resend_otp':
            email = request.session.get(
                'forgot_password_email'
            )
            if not email:
                return render(
                    request,
                    'forgot-password.html',
                    {
                        'error':
                            'OTP session expired. Please enter your email again.'
                    }
                )
            # Generate NEW OTP
            otp = str(
                random.randint(
                    100000,
                    999999
                )
            )
            # Replace old OTP
            request.session[
                'forgot_password_otp'
            ] = otp
            request.session[
                'forgot_password_otp_created'
            ] = timezone.now().isoformat()
            request.session.modified = True
            # Send NEW OTP
            try:
                send_mail(
                    'CakeStory Password Reset OTP',
                    f'''
Hello,
Your new CakeStory password reset OTP is:
{otp}
This OTP is valid for 5 minutes.
If you did not request a password reset,
please ignore this email.
Regards,
CakeStory
''',
                    settings.EMAIL_HOST_USER,
                    [email],
                    fail_silently=False,
                )
            except Exception:
                return render(
                    request,
                    'forgot-password.html',
                    {
                        'error':
                            'Unable to resend OTP. Please try again later.',
                        'otp_sent':
                            True,
                        'email':
                            email
                    }
                )
            return render(
                request,
                'forgot-password.html',
                {
                    'otp_sent':
                        True,
                    'email':
                        email,
                    'success':
                        'A new OTP has been sent to your email.'
                }
            )

        # =================================================

        # VERIFY OTP + RESET PASSWORD

        # =================================================
        elif action == 'reset_password':
            entered_otp = request.POST.get(
                'otp',
                ''
            ).strip()
            new_password = request.POST.get(
                'new_password',
                ''
            )
            confirm_password = request.POST.get(
                'confirm_password',
                ''
            )
            email = request.session.get(
                'forgot_password_email'
            )
            saved_otp = request.session.get(
                'forgot_password_otp'
            )
            created_at = request.session.get(
                'forgot_password_otp_created'
            )
            # Check OTP session
            if not email or not saved_otp or not created_at:
                return render(
                    request,
                    'forgot-password.html',
                    {
                        'error':
                            'OTP session expired. Please request a new OTP.'
                    }
                )

            # =================================================

            # CHECK OTP EXPIRY

            # =================================================
            try:
                created_time = (
                    timezone.datetime.fromisoformat(
                        created_at
                    )
                )
                if timezone.is_naive(
                    created_time
                ):
                    created_time = (
                        timezone.make_aware(
                            created_time
                        )
                    )
            except (
                ValueError,
                TypeError
            ):
                request.session.pop(
                    'forgot_password_email',
                    None
                )
                request.session.pop(
                    'forgot_password_otp',
                    None
                )
                request.session.pop(
                    'forgot_password_otp_created',
                    None
                )
                return render(
                    request,
                    'forgot-password.html',
                    {
                        'error':
                            'OTP expired. Please request a new OTP.'
                    }
                )
            # OTP valid for 5 minutes
            if (
                timezone.now() - created_time
                > timedelta(minutes=5)
            ):
                request.session.pop(
                    'forgot_password_email',
                    None
                )
                request.session.pop(
                    'forgot_password_otp',
                    None
                )
                request.session.pop(
                    'forgot_password_otp_created',
                    None
                )
                return render(
                    request,
                    'forgot-password.html',
                    {
                        'error':
                            'OTP has expired. Please request a new OTP.'
                    }
                )

            # =================================================

            # VERIFY OTP

            # =================================================
            if entered_otp != saved_otp:
                return render(
                    request,
                    'forgot-password.html',
                    {
                        'error':
                            'Invalid OTP. Please try again.',
                        'otp_sent':
                            True,
                        'email':
                            email
                    }
                )

            # =================================================

            # PASSWORD VALIDATION

            # =================================================
            if new_password != confirm_password:
                return render(
                    request,
                    'forgot-password.html',
                    {
                        'error':
                            'New passwords do not match.',
                        'otp_sent':
                            True,
                        'email':
                            email
                    }
                )
            if len(new_password) < 8:
                return render(
                    request,
                    'forgot-password.html',
                    {
                        'error':
                            'Password must be at least 8 characters long.',
                        'otp_sent':
                            True,
                        'email':
                            email
                    }
                )

            # =================================================

            # RESET PASSWORD

            # =================================================
            user = User.objects.filter(
                email=email
            ).first()
            if not user:
                return render(
                    request,
                    'forgot-password.html',
                    {
                        'error':
                            'Account not found.'
                    }
                )
            user.set_password(
                new_password
            )
            user.save()

            # =================================================

            # CLEAR OTP SESSION

            # =================================================
            request.session.pop(
                'forgot_password_email',
                None
            )
            request.session.pop(
                'forgot_password_otp',
                None
            )
            request.session.pop(
                'forgot_password_otp_created',
                None
            )

            # =================================================

            # SUCCESS

            # =================================================
            return render(
                request,
                'forgot-password.html',
                {
                    'success':
                        'Password reset successfully. You can now log in.'
                }
            )
    return render(
        request,
        'forgot-password.html'
    )

# ADD TO WISHLIST
@login_required(login_url='login')

def add_to_wishlist(request, product_id):
    product = Product.objects.get(
        id=product_id,
        available=True
    )
    Wishlist.objects.get_or_create(
        user=request.user,
        product=product
    )
    return redirect(
        request.META.get(
            'HTTP_REFERER',
            'profile'
        )
    )

# REMOVE FROM WISHLIST
@login_required(login_url='login')

def remove_from_wishlist(request, product_id):
    Wishlist.objects.filter(
        user=request.user,
        product_id=product_id
    ).delete()
    return redirect(
        request.META.get(
            'HTTP_REFERER',
            'profile'
        )
    )

# PROFILE
@login_required(login_url='login')

def profile(request):
    profile, _ = CustomerProfile.objects.get_or_create(user=request.user, defaults={'phone': ''})
    profile = request.user.customer_profile
    orders_count = request.user.orders.count()
    wishlist_count = (
        request.user.wishlist.count()
    )
    reviews_count = (
        request.user.reviews.count()
    )
    addresses_count = (
        request.user.addresses.count()
    )
    recent_orders = (
        request.user.orders
        .prefetch_related('items')
        .order_by('-created_at')[:2]
    )
    wishlist_items = (
        request.user.wishlist
        .select_related('product')
        .order_by('-created_at')
    )
    return render(
        request,
        'profile.html',
        {
            'profile': profile,
            'orders_count': orders_count,
            'wishlist_count': wishlist_count,
            'reviews_count': reviews_count,
            'addresses_count': addresses_count,
            'recent_orders': recent_orders,
            'wishlist_items': wishlist_items,
        }
    )

# PROFILE DETAILS
@login_required(login_url='login')

def profile_details(request):
    user = request.user
    profile = user.customer_profile
    if request.method == 'POST':
        full_name = request.POST.get(
            'full_name',
            ''
        ).strip()
        phone = request.POST.get(
            'phone',
            ''
        ).strip()
        name_parts = full_name.split(
            ' ',
            1
        )
        user.first_name = name_parts[0]
        if len(name_parts) > 1:
            user.last_name = name_parts[1]
        else:
            user.last_name = ''
        user.save()
        profile.phone = phone
        profile.save()
        return redirect('profile')
    return render(
        request,
        'profile-details.html',
        {
            'profile': profile
        }
    )

# ADDRESSES
@login_required(login_url='login')

def addresses(request):
    address_list = (
        request.user.addresses
        .all()
        .order_by(
            '-is_default',
            '-created_at'
        )
    )
    return render(
        request,
        'addresses.html',
        {
            'addresses': address_list
        }
    )

# ADD ADDRESS
@login_required(login_url='login')

def add_address(request):
    if request.method == 'POST':
        name = request.POST.get(
            'name'
        )
        phone = request.POST.get(
            'phone'
        )
        address = request.POST.get(
            'address'
        )
        city = request.POST.get(
            'city'
        )
        pincode = request.POST.get(
            'pincode'
        )
        Address.objects.create(
            user=request.user,
            name=name,
            phone=phone,
            address=address,
            city=city,
            pincode=pincode
        )
        return redirect(
            'addresses'
        )
    return render(
        request,
        'address-form.html'
    )

# EDIT ADDRESS
@login_required(login_url='login')

def edit_address(request, address_id):
    address = Address.objects.get(
        id=address_id,
        user=request.user
    )
    if request.method == 'POST':
        address.name = request.POST.get(
            'name'
        )
        address.phone = request.POST.get(
            'phone'
        )
        address.address = request.POST.get(
            'address'
        )
        address.city = request.POST.get(
            'city'
        )
        address.pincode = request.POST.get(
            'pincode'
        )
        address.save()
        return redirect(
            'addresses'
        )
    return render(
        request,
        'address-form.html',
        {
            'address': address
        }
    )

# DELETE ADDRESS
@login_required(login_url='login')

def delete_address(request, address_id):
    address = Address.objects.get(
        id=address_id,
        user=request.user
    )
    address.delete()
    return redirect(
        'addresses'
    )

# SET DEFAULT ADDRESS
@login_required(login_url='login')

def set_default_address(request, address_id):
    address = Address.objects.get(
        id=address_id,
        user=request.user
    )
    Address.objects.filter(
        user=request.user
    ).update(
        is_default=False
    )
    address.is_default = True
    address.save()
    return redirect(
        'addresses'
    )

# SETTINGS
@login_required(login_url='login')

def settings_view(request):
    return render(
        request,
        'settings.html'
    )

# CHANGE PASSWORD
@login_required(login_url='login')

def change_password(request):
    if request.method == 'POST':
        current_password = request.POST.get(
            'current_password',
            ''
        )
        new_password = request.POST.get(
            'new_password',
            ''
        )
        confirm_password = request.POST.get(
            'confirm_password',
            ''
        )
        if not request.user.check_password(
            current_password
        ):
            return render(
                request,
                'change-password.html',
                {
                    'error':
                        'Current password is incorrect.'
                }
            )
        if new_password != confirm_password:
            return render(
                request,
                'change-password.html',
                {
                    'error':
                        'New passwords do not match.'
                }
            )
        if len(new_password) < 8:
            return render(
                request,
                'change-password.html',
                {
                    'error':
                        'New password must be at least 8 characters long.'
                }
            )
        request.user.set_password(
            new_password
        )
        request.user.save()
        from django.contrib.auth import update_session_auth_hash
        update_session_auth_hash(
            request,
            request.user
        )
        return render(
            request,
            'change-password.html',
            {
                'success':
                    'Your password has been changed successfully.'
            }
        )
    return render(
        request,
        'change-password.html'
    )
@login_required(login_url='login')

def wishlist(request):
    wishlist_items = request.user.wishlist.select_related(
        'product'
    ).order_by('-created_at')
    return render(
        request,
        'wishlist.html',
        {
            'wishlist_items': wishlist_items,
        }
    )

def send_otp_email(email, subject, message):
    otp = str(random.randint(100000, 999999))
    send_mail(
        subject,
        message.format(otp=otp),
        settings.EMAIL_HOST_USER,
        [email],
        fail_silently=False,
    )
    return otp



def product_detail(request, product_id):
    product = get_object_or_404(Product, id=product_id, available=True)
    recommended = get_recommended_products_pandas(product, limit=4)
    in_wishlist = False
    if request.user.is_authenticated:
        in_wishlist = Wishlist.objects.filter(
            user=request.user, product=product
        ).exists()
    reviews = Review.objects.filter(
        product=product
    ).select_related('user').order_by('-created_at')[:10]
    return render(request, 'product-detail.html', {
        'product': product,
        'recommended': recommended,
        'in_wishlist': in_wishlist,
        'reviews': reviews,
    })


def get_recommended_products_pandas(product, limit=4):
    """Pandas-based recommendations: category + price + bought-together."""
    qs = Product.objects.filter(available=True).exclude(id=product.id)
    data = list(qs.values('id', 'name', 'price', 'category_id', 'image'))
    if not data:
        return []
    df = pd.DataFrame(data)
    df['price'] = df['price'].astype(float)
    df['cat_score'] = (df['category_id'] == product.category_id).astype(int) * 3
    p_price = float(product.price)
    df['price_diff'] = (df['price'] - p_price).abs()
    max_diff = df['price_diff'].max() or 1
    df['price_score'] = (1 - df['price_diff'] / max_diff) * 2
    together = (
        OrderItem.objects.filter(order__items__product=product)
        .exclude(product_id=product.id)
        .values('product_id')
        .annotate(c=Count('product_id'))
    )
    together_map = {row['product_id']: row['c'] for row in together}
    df['together_score'] = df['id'].map(together_map).fillna(0)
    df['score'] = df['cat_score'] + df['price_score'] + df['together_score']
    df = df.sort_values('score', ascending=False).head(limit)
    ids = df['id'].tolist()
    products = {p.id: p for p in Product.objects.filter(id__in=ids)}
    return [products[i] for i in ids if i in products]
