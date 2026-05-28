#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单元测试：DataManager + API + 原子写入 + 目录选择"""

import json, os, sys, tempfile, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


class TestAppDir(unittest.TestCase):
    """测试数据目录选择逻辑"""

    def test_get_app_dir_returns_valid_path(self):
        import fisherman
        d = fisherman._get_app_dir()
        self.assertTrue(os.path.isabs(d))
        self.assertTrue(os.path.exists(d))

    def test_get_data_dir_is_valid(self):
        import fisherman
        d = fisherman._get_data_dir()
        self.assertTrue(os.path.isabs(d))
        self.assertTrue(os.path.exists(d))


class TestDataManager(unittest.TestCase):
    """测试 DataManager 核心逻辑"""

    @classmethod
    def setUpClass(cls):
        import fisherman
        cls.tmp = tempfile.mkdtemp()
        fisherman.DATA_DIR = cls.tmp
        fisherman.DATA_FILE = os.path.join(cls.tmp, "data.json")

    @classmethod
    def tearDownClass(cls):
        import shutil
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        import fisherman
        # 确保每次测试前文件干净
        if os.path.exists(fisherman.DATA_FILE):
            os.remove(fisherman.DATA_FILE)
        self.dm = fisherman.DataManager()

    def test_defaults(self):
        """测试默认配置"""
        s = self.dm.settings
        self.assertEqual(s["hourly_rate"], 100)
        self.assertEqual(s["max_hours"], 8)
        self.assertEqual(s["idle_threshold"], 30)
        self.assertEqual(s["theme"], "dark")

    def test_save_and_load(self):
        """测试保存和加载"""
        self.dm.update_settings({"hourly_rate": 200})
        self.dm.save()
        # 通过文件验证
        import fisherman
        self.assertTrue(os.path.exists(fisherman.DATA_FILE))
        with open(fisherman.DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["settings"]["hourly_rate"], 200)

    def test_atomic_write(self):
        """测试原子写入不会产生损坏文件"""
        self.dm.settings["test_key"] = "test_value"
        self.dm._write_atomic()

        import fisherman
        with open(fisherman.DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["settings"]["test_key"], "test_value")
        # 确保没有残留 .tmp 文件
        self.assertFalse(os.path.exists(fisherman.DATA_FILE + ".tmp"))

    def test_save_retry(self):
        """测试 save 方法的正常执行"""
        self.dm.update_settings({"hourly_rate": 150})
        self.dm.save()
        import fisherman
        with open(fisherman.DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["settings"]["hourly_rate"], 150)

    def test_get_state_structure(self):
        """测试 get_state 返回结构"""
        s = self.dm.get_state()
        required = ["work_seconds", "active_seconds", "idle_seconds",
                     "is_idle", "work_income", "active_income", "slack_income",
                     "slack_seconds", "progress_pct", "max_income", "settings", "today_date",
                     "departure_count"]
        for key in required:
            self.assertIn(key, s, f"Missing key: {key}")

    def test_theme_in_settings(self):
        """测试 theme 字段保存在 settings 中"""
        self.dm.update_settings({"theme": "light"})
        self.assertEqual(self.dm.settings["theme"], "light")
        self.dm.save()
        import fisherman
        with open(fisherman.DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["settings"]["theme"], "light")

    def test_add_second(self):
        """测试 add_second 时间累积"""
        orig = self.dm.work_sec
        self.dm.add_second()
        self.assertEqual(self.dm.work_sec, orig + 1)

    def test_get_history(self):
        """测试历史记录"""
        history = self.dm.get_history()
        self.assertIsInstance(history, list)

    def test_get_weekly_summary(self):
        """测试周报（旧接口已升级）"""
        import fisherman
        w = self.dm.get_weekly_detail()
        for key in ["work_hours", "active_hours", "slack_hours", "departure_count", "work_income", "slack_income"]:
            self.assertIn(key, w)

    def test_monthly_detail(self):
        """测试月报"""
        m = self.dm.get_monthly_detail()
        self.assertIn("work_hours", m)
        self.assertIn("departure_count", m)

    def test_last7_detail(self):
        """测试近7日返回有数据的最近天数明细"""
        from datetime import date, timedelta
        # 模拟历史数据
        self.dm.history[(date.today() - timedelta(days=1)).isoformat()] = {
            "work_seconds": 3600, "active_seconds": 1800, "departure_count": 1,
        }
        self.dm.history[(date.today() - timedelta(days=3)).isoformat()] = {
            "work_seconds": 7200, "active_seconds": 3600, "departure_count": 2,
        }
        l7 = self.dm.get_last7_detail()
        self.assertIsInstance(l7, list)
        self.assertEqual(len(l7), 2)  # 只有2天有数据
        # 按日期降序
        self.assertTrue(l7[0]["date"] > l7[1]["date"])
        for d in l7:
            self.assertIn("date", d)
            self.assertIn("weekday", d)
            self.assertIn("slack_income", d)

    def test_departure_count_default(self):
        """测试离开次数默认为0"""
        self.assertEqual(self.dm.departure_count, 0)

    def test_departure_count_in_state(self):
        """测试 get_state 包含 departure_count"""
        s = self.dm.get_state()
        self.assertIn("departure_count", s)

    def test_departure_count_persists(self):
        """测试离开次数随数据持久化"""
        self.dm.departure_count = 5
        self.dm.save()
        import fisherman
        with open(fisherman.DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data.get("departure_count"), 5)


class TestAPI(unittest.TestCase):
    """测试 API 类"""

    @classmethod
    def setUpClass(cls):
        import fisherman
        cls.tmp = tempfile.mkdtemp()
        fisherman.DATA_DIR = cls.tmp
        fisherman.DATA_FILE = os.path.join(cls.tmp, "data.json")

    @classmethod
    def tearDownClass(cls):
        import shutil
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        import fisherman
        if os.path.exists(fisherman.DATA_FILE):
            os.remove(fisherman.DATA_FILE)
        self.dm = fisherman.DataManager()
        self.api = fisherman.API(self.dm)

    def test_settings_validation(self):
        """测试设置校验边界"""
        r = self.api.save_settings(0, 0, 0)
        self.assertEqual(r["settings"]["hourly_rate"], 10)  # min
        self.assertEqual(r["settings"]["max_hours"], 1)
        self.assertEqual(r["settings"]["idle_threshold"], 1)

        r = self.api.save_settings(2000, 20, 200)
        self.assertEqual(r["settings"]["hourly_rate"], 1000)  # max
        self.assertEqual(r["settings"]["max_hours"], 10)
        self.assertEqual(r["settings"]["idle_threshold"], 120)

    def test_theme_api(self):
        """测试主题 API"""
        t = self.api.get_theme()
        self.assertEqual(t, "dark")

        r = self.api.set_theme("light")
        self.assertTrue(r["success"])
        self.assertEqual(r["theme"], "light")
        self.assertEqual(self.dm.settings["theme"], "light")

        # 无效主题应回退
        r = self.api.set_theme("blue")
        self.assertEqual(r["theme"], "dark")

        # get_theme 应反映最新值
        t = self.api.get_theme()
        self.assertEqual(t, "dark")

    def test_theme_persists(self):
        """测试主题通过 set_theme 持久化"""
        self.api.set_theme("light")
        self.dm.save()

        import fisherman
        with open(fisherman.DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(data["settings"]["theme"], "light")

    def test_get_state(self):
        """测试 get_state"""
        s = self.api.get_state()
        self.assertIn("work_income", s)
        self.assertIn("slack_income", s)

    def test_get_history(self):
        """测试 get_history"""
        h = self.api.get_history()
        self.assertIsInstance(h, list)

    def test_get_weekly_detail_api(self):
        """测试 API 周报"""
        w = self.api.get_weekly_detail()
        self.assertIn("slack_income", w)
        self.assertIn("departure_count", w)

    def test_get_monthly_detail_api(self):
        """测试 API 月报"""
        m = self.api.get_monthly_detail()
        self.assertIn("work_hours", m)

    def test_get_last7_detail_api(self):
        """测试 API 近7日每日明细"""
        from datetime import date, timedelta
        self.api.dm.history[(date.today() - timedelta(days=1)).isoformat()] = {
            "work_seconds": 3600, "active_seconds": 1800, "departure_count": 0,
        }
        l7 = self.api.get_last7_detail()
        self.assertIsInstance(l7, list)
        self.assertEqual(len(l7), 1)
        self.assertTrue(any("date" in d for d in l7))


class TestBuildHTML(unittest.TestCase):
    """测试 HTML 构建"""

    def test_dark_theme_html(self):
        import fisherman
        html = fisherman.build_html("dark")
        self.assertIn('data-theme="dark"', html)
        self.assertIn("☀", html)

    def test_light_theme_html(self):
        import fisherman
        html = fisherman.build_html("light")
        self.assertIn('data-theme="light"', html)
        self.assertIn("🌙", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
