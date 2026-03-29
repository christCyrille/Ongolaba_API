"""
conftest.py – pytest-django fixtures shared across all tests.

Run tests:
    pip install pytest pytest-django factory-boy
    pytest
"""
import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.fixture
def api_client():
    from rest_framework.test import APIClient
    return APIClient()


@pytest.fixture
def buyer(db):
    return User.objects.create_user(
        username='buyer1', email='buyer@test.com',
        password='testpass123', first_name='Pierre', last_name='Martin',
        is_buyer=True, is_seller=False,
    )


@pytest.fixture
def seller(db):
    user = User.objects.create_user(
        username='seller1', email='seller@test.com',
        password='testpass123', first_name='Marie', last_name='Dubois',
        is_seller=True, is_buyer=False,
    )
    from core_apps.users.models import Wallet
    Wallet.objects.create(user=user)
    return user


@pytest.fixture
def buyer_client(api_client, buyer):
    api_client.force_authenticate(user=buyer)
    return api_client


@pytest.fixture
def seller_client(api_client, seller):
    api_client.force_authenticate(user=seller)
    return api_client


@pytest.fixture
def category(db):
    from core_apps.services.models import Category
    return Category.objects.create(name='Design', slug='design', icon='🎨')


@pytest.fixture
def service(db, seller, category):
    from core_apps.services.models import Service, Package
    svc = Service.objects.create(
        seller=seller, category=category,
        title='Création de logo professionnel moderne', slug='logo-pro',
        description='Service de création de logo professionnel avec fichiers sources.',
        status='active',
    )
    Package.objects.create(
        service=svc, package_type='basic', name='Basique',
        description='1 logo, 2 révisions', price=50, delivery_days=3, revisions=2,
    )
    Package.objects.create(
        service=svc, package_type='standard', name='Standard',
        description='3 propositions, 5 révisions', price=120, delivery_days=5, revisions=5,
    )
    return svc
