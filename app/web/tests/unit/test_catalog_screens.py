# trace: FR-010, FR-011, FR-012, FR-021, NFR-LG-02, NFR-SC-05, NFR-SC-03, NFR-US-04, ADDR-008, ADDR-002, ADDR-014
"""来訪者・購入者向けの商品画面（SCR-001 商品一覧、SCR-002 商品詳細・カートに入れる）の単体テスト。

期待値の根拠：FR-010〜FR-012・FR-021 の画面表示（6.x.5）と例外時の画面（6.x.7：入力値を保持して再表示、SCR-901、
SCR-004 への誘導）、NFR-LG-02（税込価格の表示）、NFR-SC-05（出力値のスクリプトを実行させない）、
NFR-SC-03（管理者はカートに入れられない）。
"""
import pytest
from django.test import Client

from cart.models import CartItem
from common.tests.unit._helpers import BASE_TIME, make_admin, make_category, make_product, make_sku, make_user
from web import views_catalog
from common.paging import Page

pytestmark = pytest.mark.django_db


# trace: FR-011, ADDR-008
def _text(response):
    return response.content.decode("utf-8")


# trace: FR-021, ADDR-002
@pytest.fixture
def buyer_client(test_support):
    test_support.set_now(BASE_TIME)
    user = make_user(name="画面 購入者")
    client = Client()
    client.force_login(user)
    return client, user


# trace: FR-010, FR-011, NFR-LG-02, ADDR-008
def test_product_list_shows_prices_with_tax_and_categories(client):
    category = make_category(name="食器")
    product = make_product("白いマグ", categories=[category])
    make_sku(product, price=1000, stock=0)
    response = client.get("/")
    assert response.status_code == 200
    text = _text(response)
    assert "白いマグ" in text and "食器" in text
    assert "1,100円（税込）／1,000円（税抜）" in text
    assert "在庫切れ" in text


# trace: FR-011, ADDR-008
def test_product_list_empty_and_selected_category(client):
    category = make_category(name="空の分類")
    response = client.get("/", {"category_id": str(category.pk)})
    text = _text(response)
    assert "該当する商品はありません。" in text
    assert "空の分類</a>（選択中）" in text


# trace: FR-011, NFR-US-04, ADDR-008
def test_product_list_keyword_too_long_message(client):
    response = client.get("/", {"keyword": "あ" * 51})
    assert response.status_code == 200
    assert "キーワードは50文字以内で入力してください。" in _text(response)


# trace: FR-011, NFR-US-04, ADDR-008
def test_product_list_other_errors_list_each_field(client):
    text = _text(client.get("/", {"sort": "bad", "page": "0"}))
    assert "検索条件に誤りがあります。" in text
    assert "並び順：" in text and "ページ：" in text


# trace: FR-011, ADDR-008
def test_product_list_paging_links(client):
    for index in range(45):
        make_sku(make_product(f"P{index:02d}"))
    text = _text(client.get("/", {"page": "2"}))
    assert "全45件（21〜40件目を表示）" in text


# trace: FR-011, ADDR-008
@pytest.mark.parametrize(
    ("current", "last", "numbers", "first", "end"),
    [(1, 1, None, None, None), (1, 2, [1, 2], False, False), (5, 10, [3, 4, 5, 6, 7], True, True),
     (10, 10, [8, 9, 10], True, False)],
)
def test_page_links_window(current, last, numbers, first, end):
    page = Page(results=[1], page=current, page_size=20, total_count=last * 20)
    links = views_catalog.page_links(page)
    if numbers is None:
        assert links is None
    else:
        assert links["numbers"] == numbers
        assert links["show_first"] is first and links["show_last"] is end
        assert links["previous"] == (current - 1 if current > 1 else None)
        assert links["next"] == (current + 1 if current < last else None)
    assert views_catalog.page_links(None) is None


# trace: FR-012, NFR-LG-02, ADDR-008
def test_product_detail_shows_skus(client):
    product = make_product("詳細品", description="説明です")
    make_sku(product, price=2000, stock=3, spec_name="大")
    make_sku(product, price=500, stock=0, spec_name="小")
    text = _text(client.get(f"/products/{product.pk}"))
    assert "詳細品" in text and "説明です" in text
    assert "2,200円（税込）／2,000円（税抜）" in text and "550円（税込）／500円（税抜）" in text


# trace: FR-012, ADDR-008
@pytest.mark.parametrize("path", ["/products/999999", "/products/abc"])
def test_product_detail_not_found_is_scr901(client, path):
    response = client.get(path)
    assert response.status_code == 404
    assert "お探しのページ・データが見つかりません" in _text(response)


# trace: FR-012, NFR-SC-05
def test_values_with_script_are_escaped(client):
    product = make_product("<script>alert('x')</script>", description="<img src=x onerror=alert(1)>")
    make_sku(product)
    for path in ("/", f"/products/{product.pk}"):
        text = _text(client.get(path))
        assert "<script>alert('x')</script>" not in text
        assert "&lt;script&gt;" in text
    assert "<img src=x onerror=alert(1)>" not in _text(client.get(f"/products/{product.pk}"))


# trace: FR-021, ADDR-008, ADDR-014
def test_add_to_cart_success_redirects_to_detail(buyer_client):
    client, user = buyer_client
    product = make_product()
    sku = make_sku(product, stock=5, spec_name="青")
    response = client.post(f"/products/{product.pk}/cart", {"sku_id": str(sku.pk), "quantity": " 2 "})
    assert response.status_code == 302
    assert response["Location"] == f"/products/{product.pk}"
    assert CartItem.objects.get(cart__user=user).quantity == 2
    assert "カートに追加しました（青、2個）。" in _text(client.get(response["Location"]))


# trace: FR-021, NFR-US-04, ADDR-008
@pytest.mark.parametrize(
    ("form", "message"),
    [({"sku_id": "x", "quantity": "1"}, "規格を選択してください。"),
     ({"quantity": "1"}, "規格を選択してください。"),
     ({"sku_id": "SKU", "quantity": "0"}, "数量は1以上の整数で入力してください。"),
     ({"sku_id": "SKU", "quantity": "１"}, "数量は1以上の整数で入力してください。")],
)
def test_add_to_cart_input_errors_redisplay(buyer_client, form, message):
    client, _ = buyer_client
    product = make_product()
    sku = make_sku(product)
    data = {key: (str(sku.pk) if value == "SKU" else value) for key, value in form.items()}
    response = client.post(f"/products/{product.pk}/cart", data)
    assert response.status_code == 200
    assert message in _text(response)
    assert not CartItem.objects.exists()


# trace: FR-021, ADDR-008
def test_add_to_cart_business_errors(buyer_client):
    client, _ = buyer_client
    product = make_product()
    sku = make_sku(product, stock=20)
    client.post(f"/products/{product.pk}/cart", {"sku_id": sku.pk, "quantity": "10"})
    limit = client.post(f"/products/{product.pk}/cart", {"sku_id": sku.pk, "quantity": "1"})
    assert "同じ規格は1注文につき10個までです（現在のカート内数量：10個）。" in _text(limit)
    scarce = make_sku(product, stock=1)
    shortage = client.post(f"/products/{product.pk}/cart", {"sku_id": scarce.pk, "quantity": "2"})
    assert "在庫が不足しています（現在の在庫数量：1個）。" in _text(shortage)


# trace: FR-021, ADDR-008
def test_add_unpublished_sku_of_other_product_is_not_found(buyer_client):
    client, _ = buyer_client
    product = make_product()
    make_sku(product)
    hidden = make_sku(make_product(published=False))
    response = client.post(f"/products/{product.pk}/cart", {"sku_id": hidden.pk, "quantity": "1"})
    assert response.status_code == 404


# trace: FR-021, NFR-SC-03, ADDR-002
def test_add_to_cart_requires_buyer_login(client, test_support):
    test_support.set_now(BASE_TIME)
    product = make_product()
    sku = make_sku(product)
    anonymous = client.post(f"/products/{product.pk}/cart", {"sku_id": sku.pk, "quantity": "1",
                                                              "return_to": f"/products/{product.pk}"})
    assert anonymous.status_code == 302
    assert anonymous["Location"] == f"/login?next=/products/{product.pk}"
    admin_client = Client()
    admin_client.force_login(make_admin())
    forbidden = admin_client.post(f"/products/{product.pk}/cart", {"sku_id": sku.pk, "quantity": "1"})
    assert forbidden.status_code == 403
    assert "この画面・操作を利用する権限がありません" in _text(forbidden)
    assert not CartItem.objects.exists()


# trace: FR-012, NFR-SC-03
def test_admin_sees_detail_without_add_button(test_support):
    test_support.set_now(BASE_TIME)
    product = make_product()
    make_sku(product)
    admin_client = Client()
    admin_client.force_login(make_admin())
    response = admin_client.get(f"/products/{product.pk}")
    assert response.status_code == 200
    assert response.context["can_add_to_cart"] is False


# trace: FR-012, ADDR-008
def test_product_screens_reject_other_methods(client):
    assert client.post("/").status_code == 405
    assert client.get("/products/1/cart").status_code == 405
