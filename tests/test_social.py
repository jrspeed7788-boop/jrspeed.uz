import html
import io
import json
import os
import re
import tempfile
import time
import unittest

import app as site
from werkzeug.security import generate_password_hash


class SocialFeatureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_db, self.old_uploads = site.DB, site.UP
        site.DB = os.path.join(self.temp.name, "test.db")
        site.UP = os.path.join(self.temp.name, "uploads")
        os.makedirs(site.UP)
        site.app.config.update(TESTING=True, MAX_CONTENT_LENGTH=24 * 1024 * 1024)
        with site.app.app_context():
            site.init_db()
            for first, phone in (("Ali", "+998901111111"), ("Vali", "+998902222222")):
                site.run(
                    "INSERT INTO users(first_name,last_name,phone,email,password,created) VALUES(?,?,?,?,?,?)",
                    (first, "Test", phone, phone + "@example.test",
                     generate_password_hash("testpass"), int(time.time())),
                )
        self.client = site.app.test_client()

    def tearDown(self):
        site.DB, site.UP = self.old_db, self.old_uploads
        self.temp.cleanup()

    def login_as(self, uid):
        with self.client.session_transaction() as session:
            session["uid"] = uid

    def test_registration_gate_and_api_authentication(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Yugurishdan oldin qizish", response.data)
        self.assertIn("Ro'yxatdan o'tish", html.unescape(response.get_data(as_text=True)))
        self.assertIn(b"Kirish", response.data)
        for mode in (b"/speed", b"/distance", b"/kick"):
            self.assertIn(b'href="' + mode + b'"', response.data)
        self.assertIn(b"Maxfiylik siyosati", response.data)
        expected_meta = b'content="EP3qwiJ7qO3vdvylOfYWREA1QGnwQUI5ZXmH1PH69w4"'
        self.assertIn(expected_meta, response.data)
        self.assertIn(b'<meta name="monetag" content="81949c6d853eba26c615b222676ebec0">', response.data)
        self.assertIn(b"https://nap5k.com/tag.min.js", response.data)
        self.assertIn(b"12397350", response.data)
        self.assertNotIn(b"mbidadm", response.data)
        self.assertNotIn(b"data-banner-id", response.data)
        for path in ("/privacy", "/contact"):
            page = self.client.get(path)
            self.assertEqual(page.status_code, 200)
            self.assertIn(expected_meta, page.data)
            self.assertIn(b'href="/"', page.data)
            self.assertIn(b'href="/privacy"', page.data)
            self.assertIn(b'href="/contact"', page.data)
        response = self.client.post("/api/presence")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["error"], "Avval tizimga kiring")
        self.login_as(1)
        self.assertIn(b"reyting", self.client.get("/").data.lower())

    def test_profile_post_accepts_video_and_renders_it(self):
        self.login_as(1)
        response = self.client.post("/post", data={
            "body": "Mashg'ulot",
            "media": (io.BytesIO(b"video"), "session.mp4"),
        }, content_type="multipart/form-data")
        self.assertEqual(response.status_code, 302)
        page = self.client.get("/u/1")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"<video", page.data)
        with site.app.app_context():
            filename = site.q("SELECT media FROM posts WHERE user_id=1", one=True)["media"]
        upload = self.client.get("/uploads/" + filename)
        self.assertEqual(upload.status_code, 200)
        upload.close()
        asset = self.client.get("/static/style.css")
        self.assertEqual(asset.status_code, 200)
        asset.close()

    def test_replacing_avatar_removes_previous_file(self):
        self.login_as(1)
        old_avatar = "1_old.png"
        old_avatar_path = os.path.join(site.UP, old_avatar)
        with open(old_avatar_path, "wb") as avatar:
            avatar.write(b"old avatar")
        with site.app.app_context():
            site.run("UPDATE users SET avatar=? WHERE id=1", (old_avatar,))

        response = self.client.post("/settings", data={
            "action": "info",
            "first_name": "Ali",
            "last_name": "Test",
            "phone": "+998901111111",
            "email": "+998901111111@example.test",
            "bio": "",
            "avatar": (io.BytesIO(b"new avatar"), "new.png"),
        }, content_type="multipart/form-data")

        self.assertEqual(response.status_code, 302)
        self.assertFalse(os.path.exists(old_avatar_path))
        with site.app.app_context():
            new_avatar = site.q("SELECT avatar FROM users WHERE id=1", one=True)["avatar"]
        self.assertTrue(os.path.isfile(os.path.join(site.UP, new_avatar)))

    def test_chat_sends_media_and_polls_messages(self):
        self.login_as(1)
        chat_page = self.client.get("/chat")
        self.assertEqual(chat_page.status_code, 200)
        self.assertIn(b"contact-search", chat_page.data)
        self.assertIn(b"Vali Test", chat_page.data)
        self.assertIn(b"Chat / Qidiruv", self.client.get("/speed").data)
        with site.app.app_context():
            site.run(
                "INSERT INTO users(first_name,last_name,phone,email,password,created) VALUES(?,?,?,?,?,?)",
                ("New", "User", "+998903333333", "new@example.test",
                 generate_password_hash("testpass"), int(time.time())),
            )
        contacts = self.client.post("/api/presence").get_json()["contacts"]
        self.assertEqual([contact["first_name"] for contact in contacts], ["New", "Vali"])
        sent = self.client.post("/api/chat/2", data={
            "body": "Salom",
            "media": (io.BytesIO(b"image"), "photo.png"),
        }, content_type="multipart/form-data")
        self.assertEqual(sent.status_code, 200)
        self.login_as(2)
        self.client.post("/api/presence")
        self.login_as(1)
        received = self.client.get("/api/chat/2?after=0")
        self.assertEqual(received.status_code, 200)
        data = received.get_json()
        self.assertTrue(data["online"])
        self.assertEqual(data["messages"][0]["body"], "Salom")
        self.assertEqual(data["messages"][0]["media_type"], "image")

        invalid = self.client.post("/api/chat/2", data={
            "media": (io.BytesIO(b"data"), "payload.exe"),
        }, content_type="multipart/form-data")
        self.assertEqual(invalid.status_code, 400)

    def test_tracker_rankings_show_all_users_and_aggregate_records(self):
        with site.app.app_context():
            site.run("INSERT INTO results(user_id,mode,value,created) VALUES(?,?,?,?)", (1, "speed", 10, 1))
            site.run("INSERT INTO results(user_id,mode,value,created) VALUES(?,?,?,?)", (1, "speed", 12, 2))
            site.run("INSERT INTO results(user_id,mode,value,created) VALUES(?,?,?,?)", (2, "speed", 11, 3))
            site.run("INSERT INTO results(user_id,mode,value,created) VALUES(?,?,?,?)", (1, "distance", 2, 1))
            site.run("INSERT INTO results(user_id,mode,value,created) VALUES(?,?,?,?)", (1, "distance", 3, 2))
            site.run("INSERT INTO results(user_id,mode,value,created) VALUES(?,?,?,?)", (2, "distance", 4, 3))
            site.run("INSERT INTO results(user_id,mode,value,created) VALUES(?,?,?,?)", (1, "kick", 40, 1))
            site.run("INSERT INTO results(user_id,mode,value,created) VALUES(?,?,?,?)", (1, "kick", 45, 2))
            site.run("INSERT INTO results(user_id,mode,value,created) VALUES(?,?,?,?)", (2, "kick", 50, 3))
            for index in range(3, 26):
                phone = f"+99890{index:07d}"
                site.run(
                    "INSERT INTO users(first_name,last_name,phone,email,password,created) VALUES(?,?,?,?,?,?)",
                    (f"Runner{index}", "Test", phone, f"runner{index}@example.test",
                     generate_password_hash("testpass"), index),
                )
                site.run("INSERT INTO results(user_id,mode,value,created) VALUES(?,?,?,?)",
                         (index, "speed", index, index))
            speed = site.leaderboard("speed")
            distance = site.leaderboard("distance")
            kick = site.leaderboard("kick")
            self.assertEqual(len(speed), 25)
            self.assertEqual((speed[0]["id"], speed[0]["v"]), (25, 25.0))
            self.assertEqual((distance[0]["id"], distance[0]["v"]), (1, 5.0))
            self.assertEqual((kick[0]["id"], kick[0]["v"]), (2, 50.0))
            self.assertEqual(site.my_rank("distance", 1), (1, 5.0))

        self.login_as(1)
        page = self.client.get("/speed")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Runner25 Test", page.data)

    def test_public_rankings_hide_private_contact_data(self):
        with site.app.app_context():
            site.run("INSERT INTO results(user_id,mode,value,created) VALUES(?,?,?,?)",
                     (1, "speed", 9.5, int(time.time())))
        response = self.client.get("/speed")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Ali Test", response.data)
        self.assertNotIn(b"+998901111111", response.data)
        self.assertNotIn(b"+998901111111@example.test", response.data)
        homepage = self.client.get("/")
        self.assertIn(b"Ali Test", homepage.data)
        for path in ("/distance", "/kick"):
            self.assertEqual(self.client.get(path).status_code, 200)
        self.assertEqual(self.client.post("/api/result", json={"mode": "speed", "value": 10}).status_code, 401)
        self.login_as(1)
        self.assertEqual(self.client.get("/speed").status_code, 200)

    def test_chat_initial_load_returns_latest_messages(self):
        with site.app.app_context():
            for index in range(110):
                site.run(
                    "INSERT INTO messages(sender_id,recipient_id,body,created) VALUES(?,?,?,?)",
                    (1, 2, str(index), index),
                )
        self.login_as(1)
        response = self.client.get("/api/chat/2?after=0")
        self.assertEqual(response.status_code, 200)
        messages = response.get_json()["messages"]
        self.assertEqual(len(messages), 100)
        self.assertEqual(messages[0]["body"], "10")
        self.assertEqual(messages[-1]["body"], "109")

    def test_phone_login_persists_session(self):
        response = self.client.post("/login", data={
            "ident": "+998 90 111 11 11",
            "password": "testpass",
        })
        self.assertEqual(response.status_code, 302)
        with self.client.session_transaction() as session:
            self.assertEqual(session["uid"], 1)
            self.assertTrue(session.permanent)
        self.assertEqual(self.client.get("/profile").status_code, 200)

    def test_logout_keeps_account_and_results_for_later_login(self):
        with site.app.app_context():
            site.run(
                "INSERT INTO results(user_id,mode,value,created) VALUES(?,?,?,?)",
                (1, "speed", 12.5, int(time.time())),
            )
        self.login_as(1)
        self.assertEqual(self.client.get("/logout").status_code, 302)
        with self.client.session_transaction() as session:
            self.assertNotIn("uid", session)

        login = self.client.post("/login", data={
            "ident": "+998 90 111 11 11",
            "password": "testpass",
        })
        self.assertEqual(login.status_code, 302)
        profile = self.client.get("/profile")
        self.assertEqual(profile.status_code, 200)
        self.assertIn(b"12.5", profile.data)
        with site.app.app_context():
            self.assertIsNotNone(site.q("SELECT id FROM users WHERE id=1", one=True))

    def test_registration_is_unique_and_count_tracks_saved_accounts(self):
        registration = {
            "first_name": "New",
            "last_name": "Runner",
            "phone": "+998 93 123 45 67",
            "email": "new.runner@example.test",
            "password": "securepass",
        }
        created = self.client.post("/register", data=registration)
        self.assertEqual(created.status_code, 302)
        with self.client.session_transaction() as session:
            self.assertTrue(session.permanent)
            registered_id = session["uid"]

        homepage = self.client.get("/")
        self.assertIn(b"<b>3</b>", homepage.data)
        self.assertEqual(self.client.get("/logout").status_code, 302)

        login = self.client.post("/login", data={
            "ident": "new.runner@example.test",
            "password": "securepass",
        })
        self.assertEqual(login.status_code, 302)
        self.assertEqual(self.client.get("/profile").status_code, 200)
        self.assertEqual(self.client.get("/logout").status_code, 302)

        duplicate = dict(registration, phone="+998931234567")
        response = self.client.post("/register", data=duplicate)
        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "Bu telefon yoki email allaqachon ro'yxatdan o'tgan.",
            html.unescape(response.get_data(as_text=True)),
        )
        with site.app.app_context():
            self.assertEqual(site.q("SELECT COUNT(*) n FROM users", one=True)["n"], 3)
            self.assertIsNotNone(site.q("SELECT id FROM users WHERE id=?", (registered_id,), one=True))

    def test_mobile_navigation_and_settings_home_link(self):
        self.login_as(1)
        settings = self.client.get("/settings")
        self.assertEqual(settings.status_code, 200)
        self.assertIn(b"Asosiyga qaytish", settings.data)
        self.assertIn(b"Bosh sahifa", settings.data)

    def test_blog_has_eight_public_articles_and_verification_tag(self):
        response = self.client.get("/blog")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data.count(b'class="blog-article"'), 8)
        self.assertEqual(response.data.count(b'class="reading-time"'), 8)
        self.assertIn(b'Maqolalar', response.data)
        self.assertIn(b'content="EP3qwiJ7qO3vdvylOfYWREA1QGnwQUI5ZXmH1PH69w4" />', response.data)

    def test_language_switch_translates_pages_and_api_responses(self):
        response = self.client.post("/language", data={"language": "ru", "next": "/blog"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/blog")
        page = self.client.get("/blog")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'<html lang="ru">', page.data)
        self.assertIn("Список статей".encode(), page.data)
        translations_json = re.search(
            rb"window\.JRSPEED_TRANSLATIONS = (.*);</script>",
            page.data,
        ).group(1)
        self.assertEqual(
            json.loads(translations_json)["GPS signal zaif..."],
            "Слабый сигнал GPS...",
        )

        self.login_as(1)
        result = self.client.post("/api/result", json={"mode": "speed", "value": 100})
        self.assertEqual(result.status_code, 400)
        self.assertEqual(result.get_json()["error"], "Значение вне допустимого диапазона.")

        unsafe_redirect = self.client.post("/language", data={
            "language": "en",
            "next": "https://example.com/",
        })
        self.assertEqual(unsafe_redirect.headers["Location"], "/")


if __name__ == "__main__":
    unittest.main()
