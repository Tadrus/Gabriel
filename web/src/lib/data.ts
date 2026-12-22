import type { SubscriptionTier } from './pricing'

export type Citation = {
  n: number
  source_id: string
  kitab: string
  ref: string
  arab: string
  terjemahan: string
}

export type TraceStep = {
  index: number
  kind: 'search' | 'eval' | 'sessions' | 'compose' | 'verify' | 'condensed'
  tool?: string
  summary?: string
  duration_ms: number
  detail?: string
  snippets?: string[]
  ok?: number
  total?: number
}

export type Message = {
  id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  citations?: Citation[]
  trace?: TraceStep[]
  created_at: string
  attachments?: string[]
  error?: string
  streaming?: boolean
}

export type Session = {
  id: string
  title: string
  summary: string
  updated_at: string
  message_count: number
  messages: Message[]
}

export type Evaluation = {
  id: string
  eval_date: string
  kind: 'harian' | 'mingguan' | 'bulanan' | 'tahunan'
  title: string
  content: string
  created_via: 'tulis' | 'unggah' | 'foto' | 'chat'
  embed_status: 'pending' | 'deferred' | 'embedded' | 'failed'
  embed_after?: string
  embed_error?: string
}

export type Source = {
  source_id: string
  kitab: string
  ref: string
  arab: string
  terjemahan: Record<string, string>
  author: string
  narrator?: string
  grade?: string
  chapter: string
}

export type BillingRow = {
  id: string
  kind: 'subscription' | 'donation'
  tier?: SubscriptionTier | null
  amount_idr: number
  fee_idr: number
  status: 'pending' | 'paid' | 'failed' | 'expired'
  paid_at?: string
  created_at: string
}

export type SearchResult = {
  rank: number
  source_id: string
  kitab: string
  ref: string
  snippet: string
  score: number
}

export const KITAB = [
  'Sahih al-Bukhari',
  'Sahih Muslim',
  "Sunan Abu Dawud",
  "Jami' at-Tirmidzi",
  "Sunan an-Nasa'i",
  'Sunan Ibnu Majah',
  'Musnad Ahmad',
  "Muwatta' Malik",
  'Riyadhus Shalihin',
  'Al-Adzkar an-Nawawi',
  'Tafsir Ibnu Katsir',
  'Tafsir Al-Qurthubi',
  'Fathul Bari',
  'Syarah Shahih Muslim',
  'Bulughul Maram',
] as const

export const SOURCES: Source[] = [
  {
    source_id: 'quran-ar-rad-28',
    kitab: "Tafsir Ibnu Katsir, QS Ar-Ra'd",
    ref: "QS Ar-Ra'd 13:28",
    arab: 'أَلَا بِذِكْرِ اللَّهِ تَطْمَئِنُّ الْقُلُوبُ',
    terjemahan: {
      id: 'Ingatlah, hanya dengan mengingat Allah hati menjadi tenang.',
      en: 'Surely in the remembrance of Allah hearts find rest.',
      zh: '的确，只有记念真主，人心才能安宁。',
      ar: 'ألا بذكر الله تطمئن القلوب.',
    },
    author: 'Ibnu Katsir',
    chapter: "Tafsir QS Ar-Ra'd",
  },
  {
    source_id: 'quran-asy-syarh-5',
    kitab: "Tafsir Ibnu Katsir, QS Al-Insyirah",
    ref: 'QS Al-Insyirah 94:5-6',
    arab: 'فَإِنَّ مَعَ الْعُسْرِ يُسْرًا ۝ إِنَّ مَعَ الْعُسْرِ يُسْرًا',
    terjemahan: {
      id: 'Maka sesungguhnya bersama kesulitan ada kemudahan. Sesungguhnya bersama kesulitan ada kemudahan.',
      en: 'For indeed, with hardship comes ease. Indeed, with hardship comes ease.',
      zh: '与艰难相伴的，确是容易；与艰难相伴的，确是容易。',
      ar: 'فإن مع العسر يسرا، إن مع العسر يسرا.',
    },
    author: 'Ibnu Katsir',
    chapter: 'Tafsir QS Al-Insyirah',
  },
  {
    source_id: 'quran-al-baqarah-286',
    kitab: 'Tafsir Al-Qurthubi, QS Al-Baqarah',
    ref: 'QS Al-Baqarah 2:286',
    arab: 'لَا يُكَلِّفُ اللَّهُ نَفْسًا إِلَّا وُسْعَهَا',
    terjemahan: {
      id: 'Allah tidak membebani seseorang melainkan sesuai dengan kesanggupannya.',
      en: 'Allah does not burden a soul beyond what it can bear.',
      zh: '真主不责成任何人，除非在其能力之内。',
      ar: 'لا يكلف الله نفسا إلا وسعها.',
    },
    author: 'Al-Qurthubi',
    chapter: 'Tafsir QS Al-Baqarah',
  },
  {
    source_id: 'quran-al-baqarah-153',
    kitab: 'Tafsir Ibnu Katsir, QS Al-Baqarah',
    ref: 'QS Al-Baqarah 2:153',
    arab: 'يَا أَيُّهَا الَّذِينَ آمَنُوا اسْتَعِينُوا بِالصَّبْرِ وَالصَّلَاةِ ۚ إِنَّ اللَّهَ مَعَ الصَّابِرِينَ',
    terjemahan: {
      id: 'Wahai orang-orang yang beriman, mintalah pertolongan dengan sabar dan salat. Sesungguhnya Allah bersama orang-orang yang sabar.',
      en: 'O you who believe, seek help through patience and prayer. Indeed, Allah is with the patient.',
      zh: '信道的人们啊，你们当借坚忍和礼拜而求祐助。真主确是与坚忍者同在的。',
      ar: 'يا أيها الذين آمنوا استعينوا بالصبر والصلاة إن الله مع الصابرين.',
    },
    author: 'Ibnu Katsir',
    chapter: 'Tafsir QS Al-Baqarah',
  },
  {
    source_id: 'quran-al-hasyr-18',
    kitab: 'Tafsir Al-Qurthubi, QS Al-Hasyr',
    ref: 'QS Al-Hasyr 59:18',
    arab: 'يَا أَيُّهَا الَّذِينَ آمَنُوا اتَّقُوا اللَّهَ وَلْتَنظُرْ نَفْسٌ مَّا قَدَّمَتْ لِغَدٍ',
    terjemahan: {
      id: 'Wahai orang-orang yang beriman, bertakwalah kepada Allah, dan hendaklah setiap diri memperhatikan apa yang telah diperbuatnya untuk hari esok.',
      en: 'O you who believe, fear Allah. And let every soul consider what it has sent forth for tomorrow.',
      zh: '信道的人们啊，你们当敬畏真主，各人应当看一看自己为明天准备了什么。',
      ar: 'يا أيها الذين آمنوا اتقوا الله ولتنظر نفس ما قدمت لغد.',
    },
    author: 'Al-Qurthubi',
    chapter: 'Tafsir QS Al-Hasyr',
  },
  {
    source_id: 'bukhari-niat-1',
    kitab: 'Sahih al-Bukhari',
    ref: 'Hadis no. 1',
    arab: 'إِنَّمَا الْأَعْمَالُ بِالنِّيَّاتِ، وَإِنَّمَا لِكُلِّ امْرِئٍ مَا نَوَى',
    terjemahan: {
      id: 'Sesungguhnya setiap amal bergantung pada niatnya, dan setiap orang hanya mendapatkan sesuai apa yang ia niatkan.',
      en: 'Actions are judged by intentions, and each person will have what they intended.',
      zh: '一切行为皆取决于意图，每个人只能得到他所举意的。',
      ar: 'إنما الأعمال بالنيات، وإنما لكل امرئ ما نوى.',
    },
    author: 'Muhammad bin Ismail al-Bukhari',
    narrator: "Umar bin al-Khaththab r.a.",
    grade: 'Sahih',
    chapter: 'Kitab Bad\'ul Wahyi',
  },
  {
    source_id: 'muslim-sabar-1',
    kitab: 'Sahih Muslim',
    ref: 'Hadis no. 2999',
    arab: 'عَجَبًا لِأَمْرِ الْمُؤْمِنِ، إِنَّ أَمْرَهُ كُلَّهُ خَيْرٌ',
    terjemahan: {
      id: 'Sungguh menakjubkan keadaan seorang mukmin; semua urusannya adalah kebaikan.',
      en: 'Wondrous is the affair of the believer; all of his affairs are good.',
      zh: '信士的事情真奇妙，他的一切事情都是好的。',
      ar: 'عجبا لأمر المؤمن إن أمره كله خير.',
    },
    author: 'Muslim bin al-Hajjaj',
    narrator: 'Suhaib bin Sinan r.a.',
    grade: 'Sahih',
    chapter: 'Kitab az-Zuhd wa ar-Raqa\'iq',
  },
  {
    source_id: 'tirmidzi-dua-1',
    kitab: "Jami' at-Tirmidzi",
    ref: 'Hadis no. 3372',
    arab: 'الدُّعَاءُ هُوَ الْعِبَادَةُ',
    terjemahan: {
      id: 'Doa adalah ibadah.',
      en: 'Supplication is worship.',
      zh: '祈祷就是崇拜。',
      ar: 'الدعاء هو العبادة.',
    },
    author: "Muhammad bin Isa at-Tirmidzi",
    narrator: "An-Nu'man bin Basyir r.a.",
    grade: 'Hasan Sahih',
    chapter: 'Kitab ad-Da\'awat',
  },
]

export const SOURCE_BY_ID = Object.fromEntries(SOURCES.map((s) => [s.source_id, s]))

export const SEED_SESSIONS: Session[] = [
  {
    id: 's-lisan-lelah',
    title: 'Menjaga lisan saat lelah',
    summary: 'Tentang rasa lelah, keinginan menyendiri, dan dzikir yang menenangkan.',
    updated_at: '2026-12-21T08:42:00+07:00',
    message_count: 2,
    messages: [
      {
        id: 'm-1',
        role: 'user',
        content: 'Aku capek banget hari ini. Rasanya pengen diam aja dan nggak ngomong sama siapa pun. Apa itu boleh?',
        created_at: '2026-12-21T08:40:00+07:00',
      },
      {
        id: 'm-2',
        role: 'assistant',
        content:
          'Boleh. Menyendiri untuk beristirahat bukan hal yang tercela, selama kamu tidak memutus hubungan atau menyakiti siapa pun. Saat hati terasa penuh, diam bisa menjadi ruang untuk kembali tenang [[1]].\n\nCobalah beri dirimu jeda yang jelas: tarik napas, minum air, lalu sebut nama Allah pelan-pelan. Beban yang kamu rasa juga tidak akan melebihi kesanggupanmu [[2]]. Jika lelah ini sudah berlangsung lama sampai mengganggu tidur dan pekerjaan, pertimbangkan untuk bicara dengan orang yang kamu percaya atau tenaga profesional.',
        citations: [
          {
            n: 1,
            source_id: 'quran-ar-rad-28',
            kitab: "Tafsir Ibnu Katsir, QS Ar-Ra'd",
            ref: "QS Ar-Ra'd 13:28",
            arab: 'أَلَا بِذِكْرِ اللَّهِ تَطْمَئِنُّ الْقُلُوبُ',
            terjemahan: 'Ingatlah, hanya dengan mengingat Allah hati menjadi tenang.',
          },
          {
            n: 2,
            source_id: 'quran-al-baqarah-286',
            kitab: 'Tafsir Al-Qurthubi, QS Al-Baqarah',
            ref: 'QS Al-Baqarah 2:286',
            arab: 'لَا يُكَلِّفُ اللَّهُ نَفْسًا إِلَّا وُسْعَهَا',
            terjemahan: 'Allah tidak membebani seseorang melainkan sesuai dengan kesanggupannya.',
          },
        ],
        trace: [
          { index: 1, kind: 'search', tool: 'rujukan.search', summary: 'Mencari di kitab', duration_ms: 420, detail: 'Kueri: lelah, diam, ketenangan hati', snippets: ["QS Ar-Ra'd 13:28", 'QS Al-Baqarah 2:286'] },
          { index: 2, kind: 'eval', tool: 'evaluations.list', summary: 'Membaca muhasabah', duration_ms: 180, detail: '3 catatan terakhir dibaca' },
          { index: 3, kind: 'compose', tool: 'answer.compose', summary: 'Menyusun jawaban', duration_ms: 940 },
          { index: 4, kind: 'verify', tool: 'rujukan.verify', summary: 'Memeriksa rujukan', duration_ms: 210, ok: 2, total: 2 },
        ],
        created_at: '2026-12-21T08:42:00+07:00',
      },
    ],
  },
  {
    id: 's-niat-kerja',
    title: 'Niat sebelum bekerja',
    summary: 'Cara meluruskan niat di pagi hari sebelum memulai pekerjaan.',
    updated_at: '2026-12-20T19:15:00+07:00',
    message_count: 2,
    messages: [
      {
        id: 'm-3',
        role: 'user',
        content: 'Bagaimana cara meluruskan niat sebelum bekerja supaya tidak cuma mengejar hasil?',
        created_at: '2026-12-20T19:12:00+07:00',
      },
      {
        id: 'm-4',
        role: 'assistant',
        content:
          'Mulailah dengan satu kalimat niat yang jelas: pekerjaan ini kamu lakukan untuk mencari rezeki yang halal, menunaikan tanggung jawab, dan memberi manfaat. Nabi ﷺ mengingatkan bahwa nilai amal bergantung pada niatnya [[1]].\n\nBila hasil belum sesuai harapan, ingat bahwa usaha yang jujur tetap bernilai. Latih juga rasa cukup dan syukur atas rezeki yang halal [[2]].',
        citations: [
          {
            n: 1,
            source_id: 'bukhari-niat-1',
            kitab: 'Sahih al-Bukhari',
            ref: 'Hadis no. 1',
            arab: 'إِنَّمَا الْأَعْمَالُ بِالنِّيَّاتِ، وَإِنَّمَا لِكُلِّ امْرِئٍ مَا نَوَى',
            terjemahan: 'Sesungguhnya setiap amal bergantung pada niatnya, dan setiap orang hanya mendapatkan sesuai apa yang ia niatkan.',
          },
          {
            n: 2,
            source_id: 'quran-al-hasyr-18',
            kitab: 'Tafsir Al-Qurthubi, QS Al-Hasyr',
            ref: 'QS Al-Hasyr 59:18',
            arab: 'يَا أَيُّهَا الَّذِينَ آمَنُوا اتَّقُوا اللَّهَ وَلْتَنظُرْ نَفْسٌ مَّا قَدَّمَتْ لِغَدٍ',
            terjemahan: 'Wahai orang-orang yang beriman, bertakwalah kepada Allah, dan hendaklah setiap diri memperhatikan apa yang telah diperbuatnya untuk hari esok.',
          },
        ],
        trace: [
          { index: 1, kind: 'search', tool: 'rujukan.search', summary: 'Mencari di kitab', duration_ms: 390, detail: 'Kueri: niat, bekerja, rezeki', snippets: ['Sahih al-Bukhari no. 1', 'QS Al-Hasyr 59:18'] },
          { index: 2, kind: 'compose', tool: 'answer.compose', summary: 'Menyusun jawaban', duration_ms: 870 },
          { index: 3, kind: 'verify', tool: 'rujukan.verify', summary: 'Memeriksa rujukan', duration_ms: 200, ok: 2, total: 2 },
        ],
        created_at: '2026-12-20T19:15:00+07:00',
      },
    ],
  },
  {
    id: 's-sabar-kecewa',
    title: 'Sabar saat kecewa',
    summary: 'Menemani rasa kecewa tanpa menutupinya.',
    updated_at: '2026-12-18T21:05:00+07:00',
    message_count: 2,
    messages: [
      {
        id: 'm-5',
        role: 'user',
        content: 'Aku kecewa sama hasil yang tidak sesuai usahaku. Rasanya mau menyerah.',
        created_at: '2026-12-18T21:02:00+07:00',
      },
      {
        id: 'm-6',
        role: 'assistant',
        content:
          'Kecewa itu wajar. Al-Qur\'an mengajak kita mencari pertolongan dengan sabar dan salat, bukan menyangkal rasa sakit [[1]]. Sabar bukan berarti diam tanpa usaha, melainkan menjaga hati tetap dekat kepada Allah sambil terus melakukan langkah yang mampu kita lakukan.\n\nCoba tuliskan satu hal kecil yang masih bisa kamu perbaiki besok. Lalu serahkan hasilnya kepada Allah.',
        citations: [
          {
            n: 1,
            source_id: 'quran-al-baqarah-153',
            kitab: 'Tafsir Ibnu Katsir, QS Al-Baqarah',
            ref: 'QS Al-Baqarah 2:153',
            arab: 'يَا أَيُّهَا الَّذِينَ آمَنُوا اسْتَعِينُوا بِالصَّبْرِ وَالصَّلَاةِ ۚ إِنَّ اللَّهَ مَعَ الصَّابِرِينَ',
            terjemahan: 'Wahai orang-orang yang beriman, mintalah pertolongan dengan sabar dan salat. Sesungguhnya Allah bersama orang-orang yang sabar.',
          },
        ],
        trace: [
          { index: 1, kind: 'search', tool: 'rujukan.search', summary: 'Mencari di kitab', duration_ms: 410, detail: 'Kueri: sabar, kecewa, usaha', snippets: ['QS Al-Baqarah 2:153'] },
          { index: 2, kind: 'sessions', tool: 'sessions.search', summary: 'Melihat sesi lain', duration_ms: 120, detail: '1 sesi terkait ditemukan' },
          { index: 3, kind: 'compose', tool: 'answer.compose', summary: 'Menyusun jawaban', duration_ms: 760 },
          { index: 4, kind: 'verify', tool: 'rujukan.verify', summary: 'Memeriksa rujukan', duration_ms: 190, ok: 1, total: 1 },
        ],
        created_at: '2026-12-18T21:05:00+07:00',
      },
    ],
  },
]

export const SEED_EVALUATIONS: Evaluation[] = [
  {
    id: 'e-1',
    eval_date: '2026-12-21',
    kind: 'harian',
    title: 'Menjaga niat di tengah pekerjaan',
    content:
      'Hari ini aku sempat tergesa-gesa dan ingin cepat selesai. Saat berhenti sejenak untuk berdzikir, aku ingat bahwa yang dinilai bukan hanya hasil, tetapi juga cara aku bekerja. Besok aku ingin memulai pekerjaan dengan niat yang jelas dan tidak membawa pulang rasa bersalah yang tidak perlu.',
    created_via: 'tulis',
    embed_status: 'embedded',
  },
  {
    id: 'e-2',
    eval_date: '2026-12-20',
    kind: 'harian',
    title: 'Lelah yang perlu dirawat',
    content:
      'Aku merasa lebih lelah dari biasanya. Aku perlu tidur lebih awal, mengurangi membuka ponsel sebelum tidur, dan tidak memaksakan diri untuk menyenangkan semua orang.',
    created_via: 'tulis',
    embed_status: 'embedded',
  },
  {
    id: 'e-3',
    eval_date: '2026-12-19',
    kind: 'harian',
    title: 'Ujian kesabaran di perjalanan',
    content:
      'Perjalanan hari ini padat dan aku sempat kesal. Aku belajar untuk tidak langsung membalas pesan saat emosi. Besok aku ingin lebih tenang.',
    created_via: 'unggah',
    embed_status: 'failed',
    embed_error: 'embed_timeout',
  },
  {
    id: 'e-4',
    eval_date: '2026-12-13',
    kind: 'mingguan',
    title: 'Minggu yang penuh tunda',
    content:
      'Pelajaran minggu ini: aku terlalu sering menunda hal kecil. Aku akan mencoba memulai dari tugas paling singkat selama sepuluh menit. Aku juga bersyukur masih diberi kesempatan untuk memperbaiki diri.',
    created_via: 'chat',
    embed_status: 'deferred',
    embed_after: '2026-12-22T00:00:00+07:00',
  },
  {
    id: 'e-5',
    eval_date: '2026-11-30',
    kind: 'bulanan',
    title: 'Catatan akhir November',
    content:
      'November mengajarkanku untuk lebih jujur melihat batas kemampuan. Aku ingin Desember lebih teratur: tidur cukup, mencatat syukur, dan menyelesaikan satu hal penting setiap hari.',
    created_via: 'tulis',
    embed_status: 'embedded',
  },
  {
    id: 'e-6',
    eval_date: '2026-11-09',
    kind: 'mingguan',
    title: 'Belajar menerima ketidakpastian',
    content:
      'Ada rencana yang berubah. Aku sempat cemas, tetapi aku belajar bahwa tugas manusia adalah berusaha dan berdoa, bukan mengendalikan semuanya.',
    created_via: 'tulis',
    embed_status: 'embedded',
  },
  {
    id: 'e-7',
    eval_date: '2026-10-31',
    kind: 'bulanan',
    title: 'Refleksi Oktober',
    content:
      'Aku belajar untuk tidak membandingkan prosesku dengan proses orang lain. Fokusku bulan ini adalah konsisten, bukan sempurna.',
    created_via: 'tulis',
    embed_status: 'embedded',
  },
]

export const SEED_MEMORY = {
  user: {
    content:
      'Karel tinggal di Yogyakarta dan sedang menyusun skripsi. Ia lebih nyaman diajak bicara dengan bahasa Indonesia yang tenang. Ia sering bekerja sampai malam dan sedang berlatih mengatur tidur.',
    used: 214,
    limit: 1500,
  },
  notes: {
    content:
      'Tema yang sering muncul: kelelahan karena pekerjaan, rasa cemas menghadapi tenggat, dan keinginan untuk lebih konsisten dalam beribadah. Ia menghargai nasihat yang singkat dan disertai rujukan.',
    used: 206,
    limit: 1500,
  },
}

export const SEED_BILLING: BillingRow[] = [
  {
    id: 'b-1',
    kind: 'donation',
    amount_idr: 50000,
    fee_idr: 0,
    status: 'paid',
    paid_at: '2026-12-02T10:14:00+07:00',
    created_at: '2026-12-02T10:12:00+07:00',
  },
  {
    id: 'b-2',
    kind: 'subscription',
    tier: 'basic',
    amount_idr: 25000,
    fee_idr: 1830,
    status: 'expired',
    paid_at: '2026-11-01T09:02:00+07:00',
    created_at: '2026-11-01T08:58:00+07:00',
  },
  {
    id: 'b-3',
    kind: 'donation',
    amount_idr: 25000,
    fee_idr: 0,
    status: 'paid',
    paid_at: '2026-10-18T20:40:00+07:00',
    created_at: '2026-10-18T20:38:00+07:00',
  },
]

export const RUJUKAN_RESULTS: Omit<SearchResult, 'rank'>[] = [
  { source_id: 'quran-al-baqarah-153', kitab: 'Tafsir Ibnu Katsir, QS Al-Baqarah', ref: 'QS Al-Baqarah 2:153', snippet: 'quran-al-baqarah-153', score: 0.94 },
  { source_id: 'muslim-sabar-1', kitab: 'Sahih Muslim', ref: 'Hadis no. 2999', snippet: 'muslim-sabar-1', score: 0.91 },
  { source_id: 'quran-asy-syarh-5', kitab: 'Tafsir Ibnu Katsir, QS Al-Insyirah', ref: 'QS Al-Insyirah 94:5-6', snippet: 'quran-asy-syarh-5', score: 0.88 },
  { source_id: 'quran-ar-rad-28', kitab: "Tafsir Ibnu Katsir, QS Ar-Ra'd", ref: "QS Ar-Ra'd 13:28", snippet: 'quran-ar-rad-28', score: 0.84 },
  { source_id: 'tirmidzi-dua-1', kitab: "Jami' at-Tirmidzi", ref: 'Hadis no. 3372', snippet: 'tirmidzi-dua-1', score: 0.79 },
  { source_id: 'quran-al-hasyr-18', kitab: 'Tafsir Al-Qurthubi, QS Al-Hasyr', ref: 'QS Al-Hasyr 59:18', snippet: 'quran-al-hasyr-18', score: 0.74 },
]

export const RUJUKAN_SUMMARY =
  'Ayat-ayat tentang sabar mengarahkan orang beriman untuk meminta pertolongan Allah dengan sabar dan salat. Sabar dipahami sebagai menahan diri sambil tetap berbuat baik, bukan berhenti berusaha. Hadis tentang keadaan mukmin menegaskan bahwa setiap keadaan dapat menjadi kebaikan bila diterima dengan syukur atau sabar.'
