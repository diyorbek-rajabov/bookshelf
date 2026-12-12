"""Create sample genres and books (uz / ru / en) with generated covers.

Covers are drawn with Pillow (solid colour + title) so seeding works offline.
Each sample has an ``ol_cover`` id; ``python manage.py fetch_covers`` then
replaces the drawn covers with real ones from Open Library.

Usage::

    python manage.py seed_books           # create or update the samples
    python manage.py seed_books --reset   # delete ALL books and genres first
"""

from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.books.models import Book, Genre
from apps.books.services.placeholders import make_cover

GENRES = [
    {
        "slug": "badiiy-adabiyot",
        "order": 10,
        "uz": "Badiiy adabiyot",
        "ru": "Художественная литература",
        "en": "Fiction",
    },
    {"slug": "falsafa", "order": 20, "uz": "Falsafa", "ru": "Философия", "en": "Philosophy"},
    {"slug": "tarix", "order": 30, "uz": "Tarix", "ru": "История", "en": "History"},
    {"slug": "fan", "order": 40, "uz": "Fan", "ru": "Наука", "en": "Science"},
    {"slug": "rivojlanish", "order": 50, "uz": "Shaxsiy rivojlanish", "ru": "Саморазвитие", "en": "Self-development"},
]

READ, READING, WANT = Book.Status.READ, Book.Status.READING, Book.Status.WANT_TO_READ

BOOKS = [
    {
        "slug": "otkan-kunlar",
        "ol_cover": None,
        "genre": "badiiy-adabiyot",
        "author": "Abdulla Qodiriy",
        "year": 1926,
        "pages": 432,
        "status": READ,
        "rating": 5,
        "color": "#7A2E2E",
        "title": {"uz": "Oʻtkan kunlar", "ru": "Минувшие дни", "en": "Bygone Days"},
        "synopsis": {
            "uz": "Toshkentlik yosh savdogar Otabek va margʻilonlik Kumushning muhabbati XIX asr oʻrtalaridagi "
            "Qoʻqon xonligi notinchliklari fonida hikoya qilinadi. Oʻzbek adabiyotidagi ilk roman.",
            "ru": "История любви молодого ташкентского купца Отабека и Кумуш из Маргилана разворачивается "
            "на фоне смут Кокандского ханства середины XIX века. Первый роман узбекской литературы.",
            "en": "The love of Otabek, a young Tashkent merchant, and Kumush of Margilan unfolds against the "
            "turmoil of the Kokand Khanate in the mid-19th century. The first novel in Uzbek literature.",
        },
        "review": {
            "uz": "Tilining goʻzalligi va qahramonlarning samimiyligi uchun qayta-qayta oʻqiyman. "
            "Har safar yangi qatlam topaman.",
            "ru": "Перечитываю ради красоты языка и искренности героев. Каждый раз нахожу новый слой.",
            "en": "I keep rereading it for the beauty of its language and the sincerity of its characters. "
            "Each time I find a new layer.",
        },
        "quote": {"uz": "", "ru": "", "en": ""},
    },
    {
        "slug": "jinoyat-va-jazo",
        "ol_cover": 15183762,
        "genre": "badiiy-adabiyot",
        "author": "Fyodor Dostoevsky",
        "year": 1866,
        "pages": 671,
        "status": READ,
        "rating": 5,
        "color": "#2F3A4A",
        "title": {"uz": "Jinoyat va jazo", "ru": "Преступление и наказание", "en": "Crime and Punishment"},
        "synopsis": {
            "uz": "Peterburglik kambagʻal talaba Raskolnikov «oliy» gʻoya yoʻlida jinoyat qiladi va oʻz vijdoni "
            "bilan ayovsiz kurashga kirishadi.",
            "ru": "Бедный петербургский студент Раскольников совершает преступление ради «высокой» идеи "
            "и вступает в беспощадную борьбу с собственной совестью.",
            "en": "Raskolnikov, a destitute student in St Petersburg, commits a crime in the name of a "
            "“higher” idea and enters a merciless struggle with his own conscience.",
        },
        "review": {
            "uz": "Psixologik keskinlik shunchalik kuchliki, kitobni yopgandan keyin ham uzoq oʻylab yurdim.",
            "ru": "Психологическое напряжение настолько сильное, что я ещё долго думал о книге "
            "после последней страницы.",
            "en": "The psychological tension is so strong that I kept thinking about it long after the last page.",
        },
        "quote": {
            "uz": "Keng aql va chuqur qalb uchun azob va ogʻriq doimo muqarrar.",
            "ru": "Страдание и боль всегда обязательны для широкого сознания и глубокого сердца.",
            "en": "Pain and suffering are always inevitable for a large intelligence and a deep heart.",
        },
    },
    {
        "slug": "gurur-va-xurofot",
        "ol_cover": 14617366,
        "genre": "badiiy-adabiyot",
        "author": "Jane Austen",
        "year": 1813,
        "pages": 432,
        "status": READ,
        "rating": 4,
        "color": "#C9A66B",
        "title": {"uz": "Gʻurur va xurofot", "ru": "Гордость и предубеждение", "en": "Pride and Prejudice"},
        "synopsis": {
            "uz": "Elizabet Bennet va janob Darsi bir-birlari haqidagi ilk taassurotlardan voz kechishni "
            "oʻrganadilar. Ingliz viloyatidagi nikoh, tabaqa va gʻurur haqida oʻtkir kinoyali roman.",
            "ru": "Элизабет Беннет и мистер Дарси учатся отказываться от первых впечатлений друг о друге. "
            "Остроумный роман о браке, сословиях и гордости в английской провинции.",
            "en": "Elizabeth Bennet and Mr Darcy learn to let go of their first impressions of each other. "
            "A witty novel about marriage, class and pride in provincial England.",
        },
        "review": {
            "uz": "Dialoglari hali ham tirik va kulgili. Yengil, ammo sayoz emas.",
            "ru": "Диалоги до сих пор живые и смешные. Лёгкая, но не поверхностная книга.",
            "en": "The dialogue is still alive and funny. Light, but never shallow.",
        },
        "quote": {
            "uz": "Hammaga maʼlum haqiqat shuki, katta boylikka ega boʻydoq yigit albatta oʻziga xotin izlaydi.",
            "ru": "Все знают, что молодой человек, располагающий средствами, должен подыскивать себе жену.",
            "en": "It is a truth universally acknowledged, that a single man in possession of a good fortune, "
            "must be in want of a wife.",
        },
    },
    {
        "slug": "mulohazalar",
        "ol_cover": 211529,
        "genre": "falsafa",
        "author": "Marcus Aurelius",
        "year": None,
        "pages": 254,
        "status": READ,
        "rating": 5,
        "color": "#5B6B5A",
        "title": {"uz": "Mulohazalar", "ru": "Наедине с собой", "en": "Meditations"},
        "synopsis": {
            "uz": "Rim imperatorining oʻzi uchun yozgan qaydlari: burch, oʻlim, sabr va aql haqida stoik mulohazalar.",
            "ru": "Записи римского императора, сделанные для самого себя: стоические размышления о долге, "
            "смерти, терпении и разуме.",
            "en": "Notes a Roman emperor wrote to himself: Stoic reflections on duty, death, patience and reason.",
        },
        "review": {
            "uz": "Ogʻir kunlarda ochadigan kitobim. Qisqa boblari istalgan sahifadan boshlashga imkon beradi.",
            "ru": "Книга, которую я открываю в трудные дни. Короткие главы можно читать с любой страницы.",
            "en": "The book I open on hard days. Its short chapters let you start on any page.",
        },
        "quote": {
            "uz": "Hayotingiz baxti fikrlaringiz sifatiga bogʻliq.",
            "ru": "Счастье твоей жизни зависит от качества твоих мыслей.",
            "en": "The happiness of your life depends upon the quality of your thoughts.",
        },
    },
    {
        "slug": "zardusht-shunday-dedi",
        "ol_cover": 7542900,
        "genre": "falsafa",
        "author": "Friedrich Nietzsche",
        "year": 1883,
        "pages": 352,
        "status": READING,
        "rating": None,
        "color": "#B5552B",
        "title": {
            "uz": "Zardusht shunday dedi",
            "ru": "Так говорил Заратустра",
            "en": "Thus Spoke Zarathustra",
        },
        "synopsis": {
            "uz": "Togʻdan tushgan donishmand Zardusht odamlarga «oliy inson» gʻoyasini va qadriyatlarni "
            "qayta baholashni vaʼz qiladi. Sheʼriy masal shaklidagi falsafa.",
            "ru": "Мудрец Заратустра спускается с гор, чтобы проповедовать людям идею сверхчеловека "
            "и переоценку ценностей. Философия в форме поэтической притчи.",
            "en": "The sage Zarathustra comes down from the mountains to preach the overman and the "
            "revaluation of values. Philosophy written as a poetic parable.",
        },
        "review": {
            "uz": "Sekin oʻqiyapman — har bir bob alohida hazm qilishni talab qiladi.",
            "ru": "Читаю медленно — каждая глава требует отдельного осмысления.",
            "en": "Reading it slowly — every chapter needs time to digest.",
        },
        "quote": {
            "uz": "Raqsga tushayotgan yulduzni tugʻish uchun inson oʻz ichida hali tartibsizlikni saqlashi kerak.",
            "ru": "Нужно носить в себе ещё хаос, чтобы быть в состоянии родить танцующую звезду.",
            "en": "One must still have chaos in oneself to be able to give birth to a dancing star.",
        },
    },
    {
        "slug": "davlat",
        "ol_cover": 15223028,
        "genre": "falsafa",
        "author": "Plato",
        "year": None,
        "pages": 416,
        "status": WANT,
        "rating": None,
        "color": "#E3DCCB",
        "title": {"uz": "Davlat", "ru": "Государство", "en": "The Republic"},
        "synopsis": {
            "uz": "Suqrot suhbatdoshlari bilan adolat nima ekanini va ideal davlat qanday qurilishini "
            "muhokama qiladi. Gʻor haqidagi mashhur masal ham shu kitobda.",
            "ru": "Сократ с собеседниками обсуждает, что такое справедливость и каким должно быть "
            "идеальное государство. Здесь же знаменитый миф о пещере.",
            "en": "Socrates and his companions debate what justice is and how an ideal state should be built. "
            "The famous allegory of the cave is here too.",
        },
        "review": {
            "uz": "Roʻyxatimda turibdi: avval Suqrot haqidagi qisqaroq dialoglarni oʻqib olmoqchiman.",
            "ru": "В моём списке: сначала хочу прочитать короткие диалоги о Сократе.",
            "en": "On my list: I want to read the shorter Socratic dialogues first.",
        },
        "quote": {
            "uz": "Ishning eng muhim qismi — uning boshlanishi.",
            "ru": "Начало — самая важная часть работы.",
            "en": "The beginning is the most important part of the work.",
        },
    },
    {
        "slug": "boburnoma",
        "ol_cover": 14294067,
        "genre": "tarix",
        "author": "Zahiriddin Muhammad Bobur",
        "year": 1530,
        "pages": 560,
        "status": READ,
        "rating": 5,
        "color": "#1F4E5F",
        "title": {"uz": "Boburnoma", "ru": "Бабур-наме", "en": "The Baburnama"},
        "synopsis": {
            "uz": "Boburning Fargʻonadan Hindistongacha boʻlgan hayot yoʻli haqidagi xotiralari: janglar, "
            "shaharlar, tabiat va odamlar.",
            "ru": "Мемуары Бабура о пути от Ферганы до Индии: сражения, города, природа и люди.",
            "en": "Babur's memoirs of his journey from Fergana to India: battles, cities, nature and people.",
        },
        "review": {
            "uz": "Hukmdor yozgan, lekin juda samimiy va kuzatuvchan kitob. Bogʻlar va mevalar haqidagi "
            "sahifalarni ayniqsa yaxshi koʻraman.",
            "ru": "Книгу написал правитель, но она удивительно искренняя и наблюдательная. "
            "Особенно люблю страницы о садах и фруктах.",
            "en": "Written by a ruler, yet remarkably candid and observant. "
            "I especially love the pages about gardens and fruit.",
        },
        "quote": {
            "uz": "Fargʻona viloyati beshinchi iqlimdindur, maʼmura kanorasida voqeʼ boʻlubtur.",
            "ru": "Область Фергана относится к пятому климату и лежит на краю обитаемого мира.",
            "en": "Farghana is situated in the fifth climate and at the limit of settled habitation.",
        },
    },
    {
        "slug": "muqaddima",
        "ol_cover": 14610151,
        "genre": "tarix",
        "author": "Ibn Khaldun",
        "year": 1377,
        "pages": 488,
        "status": READING,
        "rating": None,
        "color": "#8C6D3F",
        "title": {"uz": "Muqaddima", "ru": "Мукаддима", "en": "The Muqaddimah"},
        "synopsis": {
            "uz": "Tarixni ilmiy asosda oʻrganishga boʻlgan ilk urinishlardan biri: jamiyatlar qanday yuksaladi "
            "va nega tanazzulga yuz tutadi.",
            "ru": "Одна из первых попыток изучать историю научно: как общества возвышаются и почему приходят в упадок.",
            "en": "One of the first attempts to study history scientifically: how societies rise and why they decline.",
        },
        "review": {
            "uz": "Asabiya — guruh birdamligi haqidagi gʻoyasi bugungi jamoalar uchun ham dolzarb.",
            "ru": "Идея асабии — групповой сплочённости — актуальна даже для современных команд.",
            "en": "His idea of asabiyyah — group solidarity — feels relevant even for modern teams.",
        },
        "quote": {"uz": "", "ru": "", "en": ""},
    },
    {
        "slug": "gerodot-tarix",
        "ol_cover": 10491435,
        "genre": "tarix",
        "author": "Herodotus",
        "year": None,
        "pages": 716,
        "status": READ,
        "rating": 4,
        "color": "#6D3B47",
        "title": {"uz": "Tarix", "ru": "История", "en": "The Histories"},
        "synopsis": {
            "uz": "Yunon-fors urushlari va qadimgi dunyo xalqlari haqidagi ilk yirik tarixiy asar: "
            "afsonalar, sayohatlar va guvohliklar.",
            "ru": "Первое крупное историческое сочинение о греко-персидских войнах и народах древнего мира: "
            "легенды, путешествия и свидетельства.",
            "en": "The first major work of history, on the Greco-Persian wars and the peoples of the ancient "
            "world: legends, travels and eyewitness accounts.",
        },
        "review": {
            "uz": "Baʼzi hikoyalarga ishonish qiyin, lekin aynan shu kitobni jonli qiladi.",
            "ru": "Некоторым историям трудно поверить, но именно это делает книгу живой.",
            "en": "Some stories are hard to believe, but that is exactly what makes it so alive.",
        },
        "quote": {
            "uz": "Tinchlikda oʻgʻillar otalarini dafn etadi, urushda esa otalar oʻgʻillarini.",
            "ru": "В мирное время сыновья хоронят отцов, а на войне — отцы сыновей.",
            "en": "In peace, sons bury their fathers; in war, fathers bury their sons.",
        },
    },
    {
        "slug": "turlarning-kelib-chiqishi",
        "ol_cover": 13791769,
        "genre": "fan",
        "author": "Charles Darwin",
        "year": 1859,
        "pages": 502,
        "status": READ,
        "rating": 4,
        "color": "#3E6B48",
        "title": {
            "uz": "Turlarning kelib chiqishi",
            "ru": "Происхождение видов",
            "en": "On the Origin of Species",
        },
        "synopsis": {
            "uz": "Tabiiy tanlanish orqali evolyutsiya nazariyasini koʻplab kuzatuvlar bilan asoslab bergan kitob.",
            "ru": "Книга, обосновавшая теорию эволюции путём естественного отбора множеством наблюдений.",
            "en": "The book that grounded the theory of evolution by natural selection in a wealth of observation.",
        },
        "review": {
            "uz": "Ilmiy kitob boʻlsa-da, sabr bilan yigʻilgan kuzatuvlari tufayli qiziqarli oʻqiladi.",
            "ru": "Научная книга, но читается увлекательно благодаря терпеливо собранным наблюдениям.",
            "en": "A scientific book, yet gripping thanks to its patiently gathered observations.",
        },
        "quote": {
            "uz": "Hayotga bunday qarashda ulugʻvorlik bor.",
            "ru": "Есть величие в этом воззрении на жизнь.",
            "en": "There is grandeur in this view of life.",
        },
    },
    {
        "slug": "principia",
        "ol_cover": 12545961,
        "genre": "fan",
        "author": "Isaac Newton",
        "year": 1687,
        "pages": 974,
        "status": WANT,
        "rating": None,
        "color": "#23395B",
        "title": {
            "uz": "Natural falsafaning matematik asoslari",
            "ru": "Математические начала натуральной философии",
            "en": "Mathematical Principles of Natural Philosophy",
        },
        "synopsis": {
            "uz": "Harakat qonunlari va butun olam tortishish qonuni bayon etilgan, klassik fizikaga asos solgan asar.",
            "ru": "Труд, в котором изложены законы движения и закон всемирного тяготения, — "
            "фундамент классической физики.",
            "en": "The work that set out the laws of motion and universal gravitation — "
            "the foundation of classical physics.",
        },
        "review": {
            "uz": "Qiyin boʻlishini bilaman; zamonaviy sharhlar bilan birga oʻqishni rejalashtiryapman.",
            "ru": "Знаю, что будет трудно; планирую читать вместе с современными комментариями.",
            "en": "I know it will be hard; I plan to read it alongside a modern commentary.",
        },
        "quote": {
            "uz": "Men gipotezalar toʻqimayman.",
            "ru": "Гипотез не измышляю.",
            "en": "I frame no hypotheses.",
        },
    },
    {
        "slug": "nisbiylik-nazariyasi",
        "ol_cover": 10862312,
        "genre": "fan",
        "author": "Albert Einstein",
        "year": 1916,
        "pages": 168,
        "status": READ,
        "rating": 4,
        "color": "#D8B04A",
        "title": {
            "uz": "Nisbiylik: maxsus va umumiy nazariya",
            "ru": "О специальной и общей теории относительности",
            "en": "Relativity: The Special and General Theory",
        },
        "synopsis": {
            "uz": "Eynshteyn oʻz nazariyasini keng kitobxonlar uchun murakkab matematikasiz tushuntiradi: "
            "poyezdlar, chaqmoqlar va soatlar misolida.",
            "ru": "Эйнштейн объясняет свою теорию широкому читателю без сложной математики — "
            "на примерах поездов, молний и часов.",
            "en": "Einstein explains his theory for the general reader without heavy mathematics — "
            "through trains, lightning and clocks.",
        },
        "review": {
            "uz": "Muallifning oʻzi bergan tushuntirish eng yaxshi kirish boʻldi.",
            "ru": "Лучшим введением оказалось объяснение самого автора.",
            "en": "The best introduction turned out to be the author's own explanation.",
        },
        "quote": {"uz": "", "ru": "", "en": ""},
    },
    # -- more books (covers from Open Library) ---------------------------------
    {
        "slug": "master-va-margarita",
        "ol_cover": 15013644,
        "genre": "badiiy-adabiyot",
        "author": "Mikhail Bulgakov",
        "year": 1967,
        "pages": 480,
        "status": READ,
        "rating": 5,
        "color": "#2B2A3A",
        "title": {"uz": "Master va Margarita", "ru": "Мастер и Маргарита", "en": "The Master and Margarita"},
        "synopsis": {
            "uz": "Sehrgar Voland va uning gʻaroyib hamrohlari 1930-yillar Moskvasiga keladi. Satira, sevgi va "
            "Pontiy Pilat haqidagi roman bir-biriga chirmashib ketgan asar.",
            "ru": "Воланд и его странная свита появляются в Москве 1930-х. Сатира, история любви и роман "
            "о Понтии Пилате сплетаются в одно целое.",
            "en": "Woland and his strange retinue arrive in 1930s Moscow. Satire, a love story and a novel "
            "about Pontius Pilate weave into one.",
        },
        "review": {
            "uz": "Har oʻqiganimda boshqacha kitob boʻlib tuyuladi: goh kulgili, goh juda chuqur.",
            "ru": "Каждый раз кажется другой книгой: то смешной, то очень глубокой.",
            "en": "It feels like a different book every time: sometimes funny, sometimes very deep.",
        },
        "quote": {"uz": "Qoʻlyozmalar yonmaydi.", "ru": "Рукописи не горят.", "en": "Manuscripts don't burn."},
    },
    {
        "slug": "yuz-yillik-yolgizlik",
        "ol_cover": 15185412,
        "genre": "badiiy-adabiyot",
        "author": "Gabriel García Márquez",
        "year": 1967,
        "pages": 417,
        "status": READ,
        "rating": 5,
        "color": "#B4552D",
        "title": {"uz": "Yuz yillik yolgʻizlik", "ru": "Сто лет одиночества", "en": "One Hundred Years of Solitude"},
        "synopsis": {
            "uz": "Makondo shaharchasi va Buendia oilasining yetti avlodi tarixi — sehrli realizmning "
            "eng mashhur namunasi.",
            "ru": "История городка Макондо и семи поколений семьи Буэндиа — самый известный образец "
            "магического реализма.",
            "en": "The story of the town of Macondo and seven generations of the Buendía family — "
            "the best-known work of magical realism.",
        },
        "review": {
            "uz": "Takrorlanuvchi ismlar chalkashtiradi, lekin oxirida hammasi bitta katta tushdek yodda qoladi.",
            "ru": "Повторяющиеся имена путают, но в конце всё запоминается как один большой сон.",
            "en": "The repeating names confuse you, but in the end it all stays with you like one long dream.",
        },
        "quote": {"uz": "", "ru": "", "en": ""},
    },
    {
        "slug": "kichkina-shahzoda",
        "ol_cover": 13578797,
        "genre": "badiiy-adabiyot",
        "author": "Antoine de Saint-Exupéry",
        "year": 1943,
        "pages": 96,
        "status": READ,
        "rating": 5,
        "color": "#3A6EA5",
        "title": {"uz": "Kichkina shahzoda", "ru": "Маленький принц", "en": "The Little Prince"},
        "synopsis": {
            "uz": "Sahroda halokatga uchragan uchuvchi boshqa sayyoradan kelgan bolakay bilan tanishadi. "
            "Doʻstlik, sevgi va kattalar dunyosi haqida ertak.",
            "ru": "Лётчик, потерпевший крушение в пустыне, встречает мальчика с другой планеты. "
            "Сказка о дружбе, любви и мире взрослых.",
            "en": "A pilot stranded in the desert meets a little boy from another planet. "
            "A fable about friendship, love and the world of grown-ups.",
        },
        "review": {
            "uz": "Bolalar kitobi deb oʻylagandim, aslida kattalar uchun yozilgan ekan.",
            "ru": "Думал, что это детская книга, а оказалось — для взрослых.",
            "en": "I thought it was a children's book; it turns out it was written for adults.",
        },
        "quote": {
            "uz": "Faqat qalb bilan aniq koʻrish mumkin. Eng muhim narsa koʻzga koʻrinmaydi.",
            "ru": "Зорко одно лишь сердце. Самого главного глазами не увидишь.",
            "en": "One sees clearly only with the heart. What is essential is invisible to the eye.",
        },
    },
    {
        "slug": "1984",
        "ol_cover": 15268029,
        "genre": "badiiy-adabiyot",
        "author": "George Orwell",
        "year": 1949,
        "pages": 328,
        "status": READ,
        "rating": 4,
        "color": "#9E2B25",
        "title": {"uz": "1984", "ru": "1984", "en": "Nineteen Eighty-Four"},
        "synopsis": {
            "uz": "Hammani kuzatib turuvchi totalitar davlatda yashovchi Uinston Smit haqiqat va erkinlikni "
            "saqlab qolishga urinadi.",
            "ru": "Уинстон Смит живёт в тоталитарном государстве, которое следит за каждым, и пытается "
            "сохранить правду и свободу.",
            "en": "Winston Smith lives in a totalitarian state that watches everyone and tries to hold on "
            "to truth and freedom.",
        },
        "review": {
            "uz": "Oʻqib boʻlgach ham uzoq bezovta qilib yurdi — shuning uchun muhim kitob.",
            "ru": "После прочтения долго не отпускала — потому и важная книга.",
            "en": "It unsettled me for a long time afterwards — which is exactly why it matters.",
        },
        "quote": {
            "uz": "Katta Ogʻa seni kuzatmoqda.",
            "ru": "Большой Брат следит за тобой.",
            "en": "Big Brother is watching you.",
        },
    },
    {
        "slug": "alkimyogar",
        "ol_cover": 15075893,
        "genre": "badiiy-adabiyot",
        "author": "Paulo Coelho",
        "year": 1988,
        "pages": 208,
        "status": READ,
        "rating": 3,
        "color": "#D9A441",
        "title": {"uz": "Alkimyogar", "ru": "Алхимик", "en": "The Alchemist"},
        "synopsis": {
            "uz": "Andalusiyalik choʻpon Santyago tushida koʻrgan xazinani izlab Misr ehromlari sari yoʻlga chiqadi.",
            "ru": "Андалусский пастух Сантьяго отправляется к египетским пирамидам на поиски сокровища из своего сна.",
            "en": "Santiago, an Andalusian shepherd, sets out for the pyramids of Egypt in search of a treasure "
            "from his dream.",
        },
        "review": {
            "uz": "Yengil oʻqiladi; baʼzi joylari soddaroq, lekin yoʻlga chiqishga ilhom beradi.",
            "ru": "Читается легко; местами простовато, но вдохновляет отправиться в путь.",
            "en": "An easy read; a little simple in places, but it makes you want to set out.",
        },
        "quote": {"uz": "", "ru": "", "en": ""},
    },
    {
        "slug": "chol-va-dengiz",
        "ol_cover": 463307,
        "genre": "badiiy-adabiyot",
        "author": "Ernest Hemingway",
        "year": 1952,
        "pages": 127,
        "status": READ,
        "rating": 4,
        "color": "#4F7FA0",
        "title": {"uz": "Chol va dengiz", "ru": "Старик и море", "en": "The Old Man and the Sea"},
        "synopsis": {
            "uz": "Keksa kubalik baliqchi Santyago ochiq dengizda ulkan marlin bilan bir necha kun olishadi.",
            "ru": "Старый кубинский рыбак Сантьяго несколько дней борется в открытом море с огромным марлином.",
            "en": "Santiago, an old Cuban fisherman, battles a giant marlin for days on the open sea.",
        },
        "review": {
            "uz": "Qisqa, lekin har bir jumlasi oʻylab yozilgan.",
            "ru": "Короткая, но каждая фраза выверена.",
            "en": "Short, yet every sentence is weighed.",
        },
        "quote": {
            "uz": "Insonni yoʻq qilish mumkin, lekin uni yengib boʻlmaydi.",
            "ru": "Человека можно уничтожить, но его нельзя победить.",
            "en": "A man can be destroyed but not defeated.",
        },
    },
    {
        "slug": "hayot-mazmunini-izlab",
        "ol_cover": 15353380,
        "genre": "falsafa",
        "author": "Viktor Frankl",
        "year": 1946,
        "pages": 184,
        "status": READ,
        "rating": 5,
        "color": "#2E3B4E",
        "title": {
            "uz": "Hayot mazmunini izlab",
            "ru": "Человек в поисках смысла",
            "en": "Man's Search for Meaning",
        },
        "synopsis": {
            "uz": "Konslagerdan omon qolgan psixiatr inson eng ogʻir sharoitda ham hayotga maʼno topa olishini "
            "koʻrsatadi.",
            "ru": "Психиатр, переживший концлагерь, показывает, что человек может найти смысл даже "
            "в самых тяжёлых условиях.",
            "en": "A psychiatrist who survived the concentration camps shows that people can find meaning "
            "even in the hardest conditions.",
        },
        "review": {
            "uz": "Kichkina kitob, lekin qiyin kunlarda uni qayta-qayta eslayman.",
            "ru": "Небольшая книга, но я снова и снова вспоминаю её в трудные дни.",
            "en": "A small book that I keep coming back to on hard days.",
        },
        "quote": {"uz": "", "ru": "", "en": ""},
    },
    {
        "slug": "sapiens",
        "ol_cover": 8634250,
        "genre": "tarix",
        "author": "Yuval Noah Harari",
        "year": 2011,
        "pages": 443,
        "status": READ,
        "rating": 4,
        "color": "#E8E1D3",
        "title": {
            "uz": "Sapiens: Insoniyatning qisqacha tarixi",
            "ru": "Sapiens. Краткая история человечества",
            "en": "Sapiens: A Brief History of Humankind",
        },
        "synopsis": {
            "uz": "Ovchi-teruvchilardan bugungi kungacha: til, dehqonchilik, pul va gʻoyalar insoniyatni "
            "qanday oʻzgartirgani haqida.",
            "ru": "От охотников-собирателей до наших дней: как язык, земледелие, деньги и идеи изменили человечество.",
            "en": "From hunter-gatherers to today: how language, farming, money and ideas changed humankind.",
        },
        "review": {
            "uz": "Tarixga butunlay boshqa burchakdan qarashga oʻrgatdi.",
            "ru": "Научила смотреть на историю под совсем другим углом.",
            "en": "It taught me to look at history from a completely different angle.",
        },
        "quote": {"uz": "", "ru": "", "en": ""},
    },
    {
        "slug": "qurollar-mikroblar-va-polat",
        "ol_cover": 7884018,
        "genre": "tarix",
        "author": "Jared Diamond",
        "year": 1997,
        "pages": 480,
        "status": READING,
        "rating": None,
        "color": "#2A2A2A",
        "title": {
            "uz": "Qurollar, mikroblar va poʻlat",
            "ru": "Ружья, микробы и сталь",
            "en": "Guns, Germs, and Steel",
        },
        "synopsis": {
            "uz": "Nega ayrim xalqlar boshqalarni bosib oldi? Muallif javobni geografiya, oʻsimliklar "
            "va hayvonlardan izlaydi.",
            "ru": "Почему одни народы покорили другие? Автор ищет ответ в географии, растениях и животных.",
            "en": "Why did some peoples conquer others? The author looks for the answer in geography, "
            "plants and animals.",
        },
        "review": {
            "uz": "Hozir oʻqiyapman; dalillari juda koʻp va qiziqarli.",
            "ru": "Читаю сейчас; доводов очень много, и они увлекательны.",
            "en": "Reading it now; the evidence is abundant and fascinating.",
        },
        "quote": {"uz": "", "ru": "", "en": ""},
    },
    {
        "slug": "vaqtning-qisqacha-tarixi",
        "ol_cover": 14589690,
        "genre": "fan",
        "author": "Stephen Hawking",
        "year": 1988,
        "pages": 212,
        "status": READ,
        "rating": 4,
        "color": "#1D2B4F",
        "title": {"uz": "Vaqtning qisqacha tarixi", "ru": "Краткая история времени", "en": "A Brief History of Time"},
        "synopsis": {
            "uz": "Katta portlashdan qora tuynuklargacha: koinot va vaqt haqida keng kitobxon uchun yozilgan kitob.",
            "ru": "От Большого взрыва до чёрных дыр: книга о Вселенной и времени для широкого читателя.",
            "en": "From the Big Bang to black holes: a book about the universe and time for the general reader.",
        },
        "review": {
            "uz": "Hammasini tushunmadim, lekin osmonga boshqacha qaray boshladim.",
            "ru": "Понял не всё, но стал по-другому смотреть на небо.",
            "en": "I didn't understand all of it, but I started looking at the sky differently.",
        },
        "quote": {"uz": "", "ru": "", "en": ""},
    },
    {
        "slug": "xudbin-gen",
        "ol_cover": 133936,
        "genre": "fan",
        "author": "Richard Dawkins",
        "year": 1976,
        "pages": 360,
        "status": READ,
        "rating": 4,
        "color": "#F2EEE4",
        "title": {"uz": "Xudbin gen", "ru": "Эгоистичный ген", "en": "The Selfish Gene"},
        "synopsis": {
            "uz": "Evolyutsiyaga gen nuqtai nazaridan qarash: altruizm va hamkorlik qanday paydo boʻladi.",
            "ru": "Взгляд на эволюцию с точки зрения гена: как возникают альтруизм и сотрудничество.",
            "en": "Evolution seen from the gene's point of view: how altruism and cooperation arise.",
        },
        "review": {
            "uz": "Nomi choʻchitadi, lekin mazmuni aslida hamkorlik haqida.",
            "ru": "Название пугает, но по сути книга о сотрудничестве.",
            "en": "The title is alarming, but the book is really about cooperation.",
        },
        "quote": {"uz": "", "ru": "", "en": ""},
    },
    {
        "slug": "kosmos",
        "ol_cover": 8283901,
        "genre": "fan",
        "author": "Carl Sagan",
        "year": 1980,
        "pages": 365,
        "status": WANT,
        "rating": None,
        "color": "#141B33",
        "title": {"uz": "Kosmos", "ru": "Космос", "en": "Cosmos"},
        "synopsis": {
            "uz": "Koinot, yulduzlar va fan tarixi boʻylab sheʼriy sayohat.",
            "ru": "Поэтическое путешествие по Вселенной, звёздам и истории науки.",
            "en": "A poetic journey through the universe, the stars and the history of science.",
        },
        "review": {
            "uz": "Roʻyxatimda: avval serialini koʻrib chiqmoqchiman.",
            "ru": "В моём списке: сначала хочу посмотреть сериал.",
            "en": "On my list: I want to watch the series first.",
        },
        "quote": {"uz": "", "ru": "", "en": ""},
    },
    {
        "slug": "atom-odatlar",
        "ol_cover": 12539702,
        "genre": "rivojlanish",
        "author": "James Clear",
        "year": 2018,
        "pages": 320,
        "status": READ,
        "rating": 4,
        "color": "#F4F0E6",
        "title": {"uz": "Atom odatlar", "ru": "Атомные привычки", "en": "Atomic Habits"},
        "synopsis": {
            "uz": "Kichik odatlar qanday qilib katta natijaga olib kelishi va yaxshi odatni qanday "
            "shakllantirish haqida amaliy kitob.",
            "ru": "Практическая книга о том, как маленькие привычки ведут к большим результатам и как "
            "сформировать хорошую привычку.",
            "en": "A practical book on how tiny habits lead to big results and how to build good ones.",
        },
        "review": {
            "uz": "Bir nechta maslahatini darhol qoʻllay boshladim — ishlayapti.",
            "ru": "Несколько советов начал применять сразу — работает.",
            "en": "I started using a few of the tips right away — they work.",
        },
        "quote": {"uz": "", "ru": "", "en": ""},
    },
    {
        "slug": "tez-va-sekin-fikrlash",
        "ol_cover": 13290711,
        "genre": "rivojlanish",
        "author": "Daniel Kahneman",
        "year": 2011,
        "pages": 499,
        "status": READING,
        "rating": None,
        "color": "#FAF7F0",
        "title": {
            "uz": "Tez va sekin fikrlash",
            "ru": "Думай медленно… решай быстро",
            "en": "Thinking, Fast and Slow",
        },
        "synopsis": {
            "uz": "Fikrlashning ikki tizimi — tez, intuitiv va sekin, mantiqiy — hamda qarorlarimizdagi "
            "xatolar haqida.",
            "ru": "О двух системах мышления — быстрой интуитивной и медленной логической — и об ошибках "
            "в наших решениях.",
            "en": "On the two systems of thinking — fast and intuitive, slow and logical — and the errors "
            "in our decisions.",
        },
        "review": {
            "uz": "Sekin oʻqiyapman: har bir bob oʻz qarorlarimni qayta koʻrib chiqishga majbur qiladi.",
            "ru": "Читаю медленно: каждая глава заставляет пересмотреть собственные решения.",
            "en": "Reading it slowly: every chapter makes me rethink my own decisions.",
        },
        "quote": {"uz": "", "ru": "", "en": ""},
    },
]


class Command(BaseCommand):
    help = "Create sample genres and books with generated placeholder covers."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--reset",
            action="store_true",
            help="Delete every existing book and genre before seeding.",
        )

    @transaction.atomic
    def handle(self, *args, reset: bool = False, **options) -> None:
        if reset:
            deleted_books, _ = Book.objects.all().delete()
            Genre.objects.all().delete()
            self.stdout.write(self.style.WARNING(f"Deleted existing data ({deleted_books} objects)."))

        genres: dict[str, Genre] = {}
        for data in GENRES:
            genre, _ = Genre.objects.update_or_create(
                slug=data["slug"],
                defaults={
                    "order": data["order"],
                    "name_uz": data["uz"],
                    "name_ru": data["ru"],
                    "name_en": data["en"],
                },
            )
            genres[data["slug"]] = genre

        created = updated = 0
        for index, data in enumerate(BOOKS, start=1):
            book = Book.objects.filter(slug=data["slug"]).first() or Book(slug=data["slug"])
            is_new = book.pk is None
            book.genre = genres[data["genre"]]
            book.author = data["author"]
            book.year_published = data["year"]
            book.pages = data["pages"]
            book.status = data["status"]
            book.rating = data["rating"]
            book.order = index * 10
            book.is_published = True
            for lang in ("uz", "ru", "en"):
                setattr(book, f"title_{lang}", data["title"][lang])
                setattr(book, f"synopsis_{lang}", data["synopsis"][lang])
                setattr(book, f"my_review_{lang}", data["review"][lang])
                setattr(book, f"favorite_quote_{lang}", data["quote"][lang])
            if not book.cover:
                cover = make_cover(data["title"]["uz"], data["author"], data["color"])
                book.cover.save(f"{data['slug']}.png", cover, save=False)
                book._cover_source = "placeholder"
            elif not book.cover_source and book.cover.name.endswith(".png") and not is_new:
                # covers drawn by earlier versions of this command
                book.cover_source = "placeholder"
            book.save()
            created += is_new
            updated += not is_new

        self.stdout.write(
            self.style.SUCCESS(f"Seeded {len(genres)} genres, {created} new and {updated} updated books.")
        )
