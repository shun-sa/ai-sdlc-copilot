# 注文番号の専用シーケンス（ADDR-012：PO-＋8桁、確定の順に増加、欠番許容。巻き戻さない）。
from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0001_initial"),
    ]

    operations = [
        migrations.RunSQL(
            sql="CREATE SEQUENCE IF NOT EXISTS orders_order_number_seq AS bigint START WITH 1 INCREMENT BY 1 NO CYCLE",
            reverse_sql="DROP SEQUENCE IF EXISTS orders_order_number_seq",
        ),
    ]
