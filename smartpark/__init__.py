"""智慧停车管理系统 项目配置包。

使用 PyMySQL 作为 MySQL 的 DB-API 驱动，避免在 Windows 上编译 mysqlclient。
"""
import pymysql

pymysql.install_as_MySQLdb()

# Django 的 MySQL 后端会检查驱动版本，PyMySQL 未声明该属性时补一个可用版本号
if not hasattr(pymysql, "version_info") or pymysql.version_info < (1, 4, 3):
    pymysql.version_info = (1, 4, 13, "final", 0)