# StudyHub

Run:
    pip install -r requirements.txt
    python app.py          # open http://localhost:5000

Admin login (default): admin@studyhub.com / admin123
Change it before going live:
    ADMIN_EMAIL=you@mail.com ADMIN_PASSWORD=strongpass SECRET_KEY=long-random python app.py
(The admin is created only the first time, when the database is empty. To change later, delete studyhub.db or use Admin > Users > Reset.)

Subjects: Maths, SST, Science, IT, Hindi, English (each has its own page at /subject/<name>).
Admin > Add resource > pick the subject > upload your PDF.
Feedback: students must submit feedback once before downloading. Admin sees all feedback at the bottom of the Admin page.
To turn the requirement off: REQUIRE_FEEDBACK=0 python app.py

Email: feedback is emailed to nihshreyash18@gmail.com. Copy config.env.example to config.env and put a Gmail App Password in SMTP_PASSWORD (instructions inside). Without it, feedback is still saved and shown in the Admin page.
Support page: /support (shows nihshreyash18@gmail.com).
