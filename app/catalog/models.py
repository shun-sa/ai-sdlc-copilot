# trace: ENT-002, ENT-003, ENT-004, ENT-005, ENT-006, ENT-007, ADDR-003, ADDR-012
"""商品カタログのデータモデル（ENT-002〜ENT-007）。

導出値（税込価格・最低価格・在庫有無・低在庫）は保持しない（LDM-DEC-002）。
在庫数量0以上は検査制約でも保証する（PHY-HO-006、ADDR-003）。識別子は IDENTITY（bigint、ADDR-012）。
"""
from django.db import models

from catalog.choices import DiscountType


# trace: ENT-002
class Supplier(models.Model):
    code = models.CharField("仕入先コード", max_length=20, unique=True)
    name = models.CharField("仕入先名", max_length=100)

    class Meta:
        db_table = "catalog_supplier"
        verbose_name = "仕入先"


# trace: ENT-003
class Category(models.Model):
    code = models.CharField("分類コード", max_length=30, unique=True)
    name = models.CharField("分類名", max_length=50)
    parent = models.ForeignKey("self", verbose_name="親分類", null=True, blank=True, on_delete=models.PROTECT,
                               related_name="children")
    depth = models.PositiveSmallIntegerField("深さ")
    display_order = models.PositiveSmallIntegerField("表示順", default=0)

    class Meta:
        db_table = "catalog_category"
        verbose_name = "商品分類"
        constraints = [
            # 親分類が値なし（最上位）どうしでも分類名は一意（PHY-HO-003）
            models.UniqueConstraint(fields=["parent", "name"], name="catalog_category_parent_name_uniq",
                                    nulls_distinct=False),
            models.CheckConstraint(condition=models.Q(depth__gte=1, depth__lte=3), name="catalog_category_depth_range"),
            models.CheckConstraint(condition=models.Q(display_order__lte=999), name="catalog_category_order_range"),
        ]


# trace: ENT-004
class Product(models.Model):
    code = models.CharField("商品コード", max_length=20, unique=True)
    name = models.CharField("商品名", max_length=100)
    description = models.TextField("商品説明", blank=True, default="")
    is_published = models.BooleanField("公開状態", default=True)
    registered_at = models.DateTimeField("登録日時")
    categories = models.ManyToManyField(Category, through="ProductCategory", related_name="products")

    class Meta:
        db_table = "catalog_product"
        verbose_name = "商品"
        indexes = [models.Index(fields=["is_published", "registered_at"], name="catalog_product_pub_reg_idx")]


# trace: ENT-005
class ProductCategory(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="category_links")
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="product_links")

    class Meta:
        db_table = "catalog_product_category"
        verbose_name = "商品分類所属"
        constraints = [
            models.UniqueConstraint(fields=["product", "category"], name="catalog_product_category_uniq"),
        ]


# trace: ENT-006, ADDR-003
class Sku(models.Model):
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="skus")
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="skus")
    sku = models.CharField("SKU", max_length=32, unique=True)
    spec_name = models.CharField("規格名", max_length=50)
    price = models.IntegerField("税抜価格")
    stock_quantity = models.IntegerField("在庫数量")
    updated_at = models.DateTimeField("更新日時")

    class Meta:
        db_table = "catalog_sku"
        verbose_name = "在庫単位"
        constraints = [
            models.CheckConstraint(condition=models.Q(price__gte=0, price__lte=9999999), name="catalog_sku_price_range"),
            # 在庫数量は常に0以上（PHY-HO-006）
            models.CheckConstraint(condition=models.Q(stock_quantity__gte=0), name="catalog_sku_stock_non_negative"),
        ]


# trace: ENT-007
class Coupon(models.Model):
    code = models.CharField("クーポンコード", max_length=20, unique=True)
    name = models.CharField("クーポン名", max_length=50)
    discount_type = models.CharField("割引方式", max_length=16, choices=DiscountType.choices)
    discount_value = models.IntegerField("割引値")
    min_purchase_amount = models.IntegerField("最低購入金額", default=0)
    valid_from = models.DateTimeField("有効開始日時")
    valid_to = models.DateTimeField("有効終了日時")

    class Meta:
        db_table = "catalog_coupon"
        verbose_name = "クーポン"
        constraints = [
            models.CheckConstraint(condition=models.Q(valid_from__lte=models.F("valid_to")),
                                   name="catalog_coupon_period_valid"),
            models.CheckConstraint(condition=models.Q(discount_type__in=DiscountType.values),
                                   name="catalog_coupon_type_valid"),
            models.CheckConstraint(
                condition=(
                    models.Q(discount_type=DiscountType.FIXED_AMOUNT, discount_value__gte=1,
                             discount_value__lte=9999999)
                    | models.Q(discount_type=DiscountType.PERCENTAGE, discount_value__gte=1, discount_value__lte=100)
                ),
                name="catalog_coupon_value_range",
            ),
            models.CheckConstraint(condition=models.Q(min_purchase_amount__gte=0, min_purchase_amount__lte=9999999),
                                   name="catalog_coupon_min_purchase_range"),
        ]
