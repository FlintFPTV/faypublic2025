import json
from dateutil import tz
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.csrf import csrf_exempt
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login, authenticate
from django.contrib.admin.views.decorators import staff_member_required
from django.forms import modelformset_factory
import userprofile
from userprofile.models import UserProfile
from django.contrib.auth.models import User
from django.db import transaction
from django.db.models import Q
from .models import CHECKOUT_24HR, CHECKOUT_TIMEFRAMES, Equipment, EquipmentCategory, EquipmentCheckout, ClosedDay
from .forms import EquipmentCheckoutForm
import arrow
from .models import RESERVED, CHECKED_OUT
from project.models import Project
from django.http import JsonResponse
import dateutil
from django import forms
from functools import partial
from datetime import datetime
from django.utils import timezone
from django.utils.timezone import make_aware
DateInput = partial(forms.DateInput, {'class': 'datepicker'})

# Create your views here.

def equipment_category(request, slug):
    category = get_object_or_404(EquipmentCategory, slug=slug)
    equipment = Equipment.objects.filter(category=category)
    categories = EquipmentCategory.objects.all()

    search = ''
    if request.GET.get('q') and len(request.GET['q']) > 0:
        search = request.GET['q']
        # equipment = Equipment.objects.filter(make__icontains=search)
        equipment = equipment.filter(
            Q(make__icontains=search) | Q(model__icontains=search)
        )

    return render(
        request,
        'equipment_list.html',
        context={
            'search': search,
            'equipment': equipment,
            'categories': categories,
            'category': category
        }
    )

def equipment_list(request):
    equipment = Equipment.objects.all()
    categories = EquipmentCategory.objects.all()

    search = ''
    if request.GET.get('q') and len(request.GET['q']) > 0:
        search = request.GET['q']
        # equipment = Equipment.objects.filter(make__icontains=search)
        equipment = equipment.filter(
            Q(make__icontains=search) | Q(model__icontains=search)
        )

    return render(
        request,
        'equipment_list.html',
        context={
            'search': search,
            'equipment': equipment,
            'categories': categories
        }
    )


def compute_due_date(timeframe, checkout_date):
    if timeframe == 'CHECKOUT_3HR':
        res = arrow.get(checkout_date)
        due = res.shift(hours=3)

        return due.datetime

    elif timeframe == "CHECKOUT_24HR":
        res = arrow.get(checkout_date)
        due = res.shift(days=1).replace(hour=19)

        # mon=0, tues=1, wed=2, thurs=3, fri=4, sat=5, sun=6
        # if due on wed or sun, shift one day
        # this is a naive shift, more handling will be done in the checkout_or_due_date_on_closed_day function
        if due.weekday() == 2 or due.weekday() == 6:
            due = due.shift(days=1)

        return due.datetime

    elif timeframe == "CHECKOUT_WEEK":
        res = arrow.get(checkout_date)

        # always due on a tuesday
        # shift a day to combat reserved-on-tues/due-on-tues
        due = res.shift(days=+1).shift(weekday=1).replace(hour=19)

        return due.datetime
    return None

def closed_on_day(date):
    weekday = arrow.get(date).weekday()
    closed_days = ClosedDay.objects.filter(
        Q(day_of_week=weekday)
        & (
            (Q(begin_date=None) & Q(end_date=None))
            | (Q(begin_date__lte=date) & Q(end_date=None))
            | (Q(begin_date=None) & Q(end_date__gte=date))
            | (Q(begin_date__lte=date) & Q(end_date__gte=date))
        )
    )

    return len(closed_days) > 0

@login_required
def equipment_details(request, slug):
    equipment = get_object_or_404(Equipment, slug=slug)

    return render(
        request,
        'equipment_details.html',
        context={
            'equipment': equipment,
        }
    )


@login_required
def cancel_checkout(request, checkout_id):
    checkout = get_object_or_404(EquipmentCheckout, id=checkout_id)

    if checkout.user == request.user and checkout.checkout_status == 'RESERVED':
        checkout.checkout_status = 'CANCELED'
        checkout.save()

    return redirect('user_checkouts')


def item_checkouts(request, item_id):
    start = request.GET.get('start')
    end = request.GET.get('end')

    start_date = arrow.get(start, 'YYYY-MM-DDThh:mm:ss').datetime
    end_date = arrow.get(end, 'YYYY-MM-DDThh:mm:ss').datetime


    all_checkouts = EquipmentCheckout.objects.filter(
        (Q(checkout_status='RESERVED')
        | Q(checkout_status='CHECKED_OUT'))
        & (Q(checkout_date__gte=start_date)
        | Q(due_date__lte=end_date))
        & Q(equipment__id=item_id)
    )

    checkouts = []
    for checkout in all_checkouts:

        print(checkout.checkout_date)

        # checkout_date = checkout.checkout_date.strftime('%Y-%m-%d %H:%M')
        # due_date = checkout.due_date.strftime('%Y-%m-%d %H:%M')
        checkout_date = arrow.get(checkout.checkout_date).shift(hours=-5).datetime
        due_date = arrow.get(checkout.due_date).shift(hours=-5).datetime
        checkouts.append({
            'equipment_id': checkout.equipment.id,
            'equipment_name': checkout.equipment.name(),
            'checkout_timeframe': checkout.equipment.checkout_timeframe,
            'start': checkout_date,
            'end': due_date,
            'status': checkout.checkout_status,
            'title': checkout.equipment.name(),
            'allDay': False
        })

    return JsonResponse(checkouts, safe=False)


@staff_member_required
def admin_calendar(request):
    return render(
        request,
        'admin_calendar.html',
        context={
        }
    )

@staff_member_required
def admin_events(request):
    start = request.GET.get('start')
    end = request.GET.get('end')

    start_date = arrow.get(start, 'YYYY-MM-DDThh:mm:ss').shift(hours=-5).datetime
    end_date = arrow.get(end, 'YYYY-MM-DDThh:mm:ss').shift(hours=-5).datetime


    all_checkouts = EquipmentCheckout.objects.filter(
        (Q(checkout_status='RESERVED')
        | Q(checkout_status='CHECKED_OUT'))
        & (Q(checkout_date__gte=start_date)
        & Q(due_date__lte=end_date))
    )

    checkouts = []
    for checkout in all_checkouts:

        print(checkout.checkout_date)

        checkout_date = arrow.get(checkout.checkout_date).datetime
        due_date = arrow.get(checkout.due_date).datetime
        checkouts.append({
            'equipment_id': checkout.equipment.id,
            'equipment_name': checkout.equipment.name(),
            'checkout_timeframe': checkout.equipment.checkout_timeframe,
            'start': checkout_date,
            'end': due_date,
            'status': checkout.checkout_status,
            'title': str(checkout.user) + ' - ' + checkout.equipment.name(),
            'allDay': False,
            'displayEventTime': True,
            'displayEventEnd': True
        })

    return JsonResponse(checkouts, safe=False)

def user_has_overdue_checkout(user):
    now = timezone.now()
    overdue_checkouts = EquipmentCheckout.objects.filter(
        Q(user=user)
        & Q(checkout_status='CHECKED_OUT')
        & Q(due_date__lte=now)
    )
    return len(overdue_checkouts) > 0

def user_has_required_badges(user, equipment):
    if user.is_superuser:
        return True

    try:
        profile = UserProfile.objects.get(user=user)
        return profile.can_checkout_equipment(equipment)
    except:
        registrations = user.classregistration_set.filter(completed=True)
        badges = []

        for reg in registrations:
            sect = reg.class_section
            course = sect.class_key
            for badge in course.awarded_badges.all():
                badges.append(badge)

        for req in equipment.prerequisite_badges.all():
            if req not in badges:
                return False

        return True

def user_has_current_checkout(user, item):
    today = arrow.utcnow().date()
    checkouts = EquipmentCheckout.objects.filter(
        Q(equipment=item)
        & Q(user=user)
        & (
            Q(checkout_status='RESERVED')
            | Q(checkout_status='CHECKED_OUT')
        )
    )
    return len(checkouts) > 0

def available_units(item, start_date, end_date):
    all_item_checkouts = EquipmentCheckout.objects.filter(equipment=item)
    checked_out_on_date = all_item_checkouts.filter(
        (Q(checkout_date__gte=start_date) & Q(checkout_date__lte=end_date) & Q(due_date__gte=end_date)) # overlaps the checkout_date
        | (Q(checkout_date__lte=start_date) & Q(due_date__gte=start_date) &Q(due_date__lte=end_date)) # overlaps the due_date
        | (Q(checkout_date__lte=start_date) & Q(due_date__gte=end_date)) # within checkout_date and due_date
        | (Q(checkout_date__gte=start_date) & Q(due_date__lte=end_date)) # wraps checkout_date and due_date
    )
    checked_out_by_status = checked_out_on_date.filter(Q(checkout_status=RESERVED) | Q(checkout_status=CHECKED_OUT))

    return item.quantity - len(checked_out_by_status)

TIMEFRAME_LABELS = dict(CHECKOUT_TIMEFRAMES)


def get_checkout_user(request, data):
    if request.user.is_superuser:
        user_id = data.get('user_id')
        if not user_id:
            return None, 'User not selected'

        try:
            return User.objects.get(id=user_id), None
        except User.DoesNotExist:
            return None, 'User does not exist'

    return request.user, None


def get_projects_for_user(user):
    return Project.objects.filter(
        Q(owner=user) | Q(users=user)
    ).distinct().order_by('title')


def get_checkout_project(user, project_id):
    try:
        project = Project.objects.get(id=project_id)
    except (Project.DoesNotExist, TypeError, ValueError):
        return None, 'Project does not exist'

    if project.owner_id != user.id and not project.users.filter(id=user.id).exists():
        return None, 'Project does not belong to selected user'

    return project, None


def build_checkout_datetime(checkout_start_date, checkout_time):
    if checkout_start_date in (None, '') or checkout_time in (None, ''):
        return None

    try:
        checkout_hour = int(checkout_time)
        parsed_date = datetime.strptime(checkout_start_date, '%Y-%m-%d')
    except (TypeError, ValueError):
        return None

    return make_aware(
        parsed_date.replace(hour=checkout_hour),
        timezone.get_current_timezone()
    )


def serialize_checkout(checkout):
    return {
        'equipment_id': checkout.equipment.id,
        'equipment_name': checkout.equipment.name(),
        'checkout_timeframe': checkout.equipment.checkout_timeframe,
        'start': checkout.checkout_date,
        'end': checkout.due_date,
        'status': checkout.checkout_status,
        'title': str(checkout.user) + ' - ' + checkout.equipment.name()
    }


def validate_checkout_cart(user, equipment_ids, checkout_date, project_id=None, require_project=False):
    unique_equipment_ids = []
    for equipment_id in equipment_ids or []:
        if equipment_id not in unique_equipment_ids:
            unique_equipment_ids.append(equipment_id)

    summary = {
        'valid': False,
        'top_errors': [],
        'items': [],
        'project_valid': not require_project,
        'project_error': None,
        'global_timeframe': CHECKOUT_24HR if len(unique_equipment_ids) > 1 else None,
        'global_timeframe_label': TIMEFRAME_LABELS.get(CHECKOUT_24HR) if len(unique_equipment_ids) > 1 else None,
    }

    if not user:
        summary['top_errors'].append('User not selected')
        return summary

    if not unique_equipment_ids:
        summary['top_errors'].append('Your cart is empty')

    if not checkout_date:
        summary['top_errors'].append('Select a checkout date and time')

    project = None
    if require_project:
        project, project_error = get_checkout_project(user, project_id)
        if project_error:
            summary['project_error'] = project_error
            summary['top_errors'].append(project_error)
        else:
            summary['project_valid'] = True

    if user and user_has_overdue_checkout(user):
        summary['top_errors'].append('User has overdue checkouts')

    if summary['top_errors'] and not checkout_date:
        return summary

    for equipment_id in unique_equipment_ids:
        equipment_errors = []
        equipment = None
        due_date = None
        checkout_timeframe = None

        try:
            equipment = Equipment.objects.get(id=int(equipment_id))
        except (Equipment.DoesNotExist, TypeError, ValueError):
            summary['items'].append({
                'equipment_id': equipment_id,
                'equipment_name': 'Unknown equipment',
                'checkout_timeframe': None,
                'checkout_timeframe_label': None,
                'available_units': 0,
                'due_date': None,
                'due_date_display': None,
                'errors': ['Equipment does not exist'],
            })
            continue

        checkout_timeframe = summary['global_timeframe'] or equipment.checkout_timeframe

        if checkout_date:
            due_date = compute_due_date(checkout_timeframe, checkout_date)

            if closed_on_day(checkout_date):
                equipment_errors.append('We are closed that day')

            if not available_units(equipment, checkout_date, due_date):
                equipment_errors.append('No units available for selected checkout window')

        if user_has_current_checkout(user, equipment):
            equipment_errors.append('User already has this item checked out or reserved')

        if not user_has_required_badges(user, equipment):
            equipment_errors.append('User does not have the required badges')

        summary['items'].append({
            'equipment_id': equipment.id,
            'equipment_name': equipment.name(),
            'checkout_timeframe': checkout_timeframe,
            'checkout_timeframe_label': TIMEFRAME_LABELS.get(checkout_timeframe),
            'available_units': available_units(equipment, checkout_date, due_date) if checkout_date else equipment.available(),
            'due_date': due_date.isoformat() if due_date else None,
            'due_date_display': arrow.get(due_date).to('US/Central').format('MMM D, YYYY [at] h:mm A') if due_date else None,
            'errors': equipment_errors,
        })

    summary['valid'] = (
        len(summary['top_errors']) == 0
        and all(len(item['errors']) == 0 for item in summary['items'])
        and (summary['project_valid'] or not require_project)
    )

    return summary

@csrf_exempt
@staff_member_required
def get_user_projects_json(request):
    data = json.loads(request.body)

    if data.get('user_id'):
        user = None
        try:
            user = User.objects.get(id=data.get('user_id'))
        except:
            return JsonResponse({ 'error': 'User does not exist' }, status=404)

        # the user has no overdue checkouts
        if user_has_overdue_checkout(user):
            return JsonResponse({ 'error': 'User has overdue checkouts' }, status=400)

        projects = []
        for p in get_projects_for_user(user):
            projects.append({ 'id': p.id, 'title': p.title })

        return JsonResponse({ 'projects': projects }, status=200)

    return JsonResponse({ 'error': 'Invalid request' }, status=400)

@csrf_exempt
@login_required
def check_user_can_check_out_equipment(request):
    data = json.loads(request.body)

    if data.get('equipment_id') and data.get('checkout_start_date'):
        user, user_error = get_checkout_user(request, data)
        if user_error:
            return JsonResponse({ 'error': user_error }, status=400)

        equipment = None
        equipment_id = data.get('equipment_id')

        if not equipment_id:
            return JsonResponse({ 'error': 'Invalid selection' }, status=400)

        try:
            equipment = Equipment.objects.get(id=equipment_id)
        except:
            return JsonResponse({ 'error': 'Invalid selection' }, status=400)


        # there are available units
        checkout_date = build_checkout_datetime(data.get('checkout_start_date'), data.get('checkout_time') or 10)
        if not checkout_date:
            return JsonResponse({ 'error': 'Invalid checkout date' }, status=400)
        due_date = compute_due_date(equipment.checkout_timeframe, checkout_date)
        if not available_units(equipment, checkout_date, due_date):
            return JsonResponse({ 'error': 'No units available for selected checkout date' }, status=400)

        # the user does not currently have the item checked out
        if user_has_current_checkout(user, equipment):
            return JsonResponse({ 'error': 'User has item checked out' }, status=400)

        # the user has the prerequisite classes/badges
        if not user_has_required_badges(user, equipment):
            return JsonResponse({ 'error': 'User does not have prerequisite badges' }, status=400)

        return JsonResponse({ 'valid': True }, status=200)

    return JsonResponse({ 'error': 'Invalid request, equipment and checkout date required' }, status=400)

@csrf_exempt
@login_required
def checkout_cart_status(request):
    data = json.loads(request.body)
    user, user_error = get_checkout_user(request, data)
    checkout_date = build_checkout_datetime(
        data.get('checkout_start_date'),
        data.get('checkout_time')
    )

    summary = validate_checkout_cart(
        user=user if not user_error else None,
        equipment_ids=data.get('equipment_ids') or [],
        checkout_date=checkout_date,
        project_id=data.get('project_id'),
        require_project=False
    )

    if user_error and user_error not in summary['top_errors']:
        summary['top_errors'].insert(0, user_error)

    return JsonResponse(summary, status=200)


@csrf_exempt
@login_required
def handle_equipment_checkout_form(request):
    data = json.loads(request.body)

    checkout_start_date = data.get('checkout_start_date')
    checkout_time = data.get('checkout_time')
    project_id = data.get('project_id')
    equipment_ids = data.get('equipment_ids')
    user, user_error = get_checkout_user(request, data)
    if user_error:
        return JsonResponse({ 'error': user_error }, status=400)

    checkout_date = build_checkout_datetime(checkout_start_date, checkout_time)
    summary = validate_checkout_cart(
        user=user,
        equipment_ids=equipment_ids,
        checkout_date=checkout_date,
        project_id=project_id,
        require_project=True
    )

    if not summary['valid']:
        return JsonResponse(summary, status=400)

    project, _ = get_checkout_project(user, project_id)
    created_checkouts = []

    with transaction.atomic():
        for item in summary['items']:
            equipment = Equipment.objects.get(id=item['equipment_id'])
            due_date = arrow.get(item['due_date']).datetime
            checkout = EquipmentCheckout.objects.create(
                user=user,
                equipment=equipment,
                project=project,
                checkout_date=checkout_date,
                due_date=due_date
            )
            created_checkouts.append(serialize_checkout(checkout))

    return JsonResponse({
        'checkouts': created_checkouts,
        'message': 'Equipment reserved successfully.'
    }, safe=False, status=200)

@login_required
def checkout_page(request):
    users = None
    user_projects = None
    equipment_list = Equipment.objects.all()

    if request.user.is_superuser:
        users = User.objects.all()
    else:
        user_projects = get_projects_for_user(request.user)

    return render(
        request,
        'checkout_page.html',
        context={
            'users': users,
            'user_projects': user_projects,
            'equipment_list': equipment_list,
        }
    )
