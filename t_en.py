from comun import *
FICHERO='digital-nomad-tax-service-spain.html'
TITULO='Digital nomad in Spain in 2027: tax and Social Security'
DESC='Working remotely from Spain? On €60,000 a year you pay €14,400 under the Beckham Law or €14,528 without it (single, Valencia). Social Security and deadlines.'
C='en-contact.html?pagina=digital-nomad-tax-service-spain.html'
WA='https://wa.me/34614365547?text=Hello%2C%20I%20work%20remotely%20and%20would%20like%20a%20quote.%20Where%20I%20live%20now%3A%20__.%20Employee%20or%20freelance%3A%20__.%20Country%20of%20my%20employer%20or%20clients%3A%20__.%20Nationality%3A%20__.%20Date%20I%20move%20or%20moved%20to%20Spain%3A%20__.%20Income%20a%20year%3A%20__.'
CTA1=f'<a class="btn btn--primary" href="{C}">Request a quote</a><a class="btn btn--ghost" href="{WA}" target="_blank" rel="noopener">WhatsApp us</a>'
CTA2=f'<a class="btn btn--onnavy" href="{C}">Request a quote in writing</a><a class="btn btn--onnavy-ghost" href="{WA}" target="_blank" rel="noopener">WhatsApp us</a>'
NAV=[('amounts','What you pay'),('social-security','Social Security'),('filing','What is filed'),('what-we-need','Documents'),('contact','Contact')]
LEAD='If you live in Spain and work remotely for a company abroad or for your own clients, we work out where you pay tax and Social Security, check whether the Beckham Law suits you, and file your registrations and returns here. Grupo Avanza Consultores is a tax and accounting advisory firm in Paterna (Valencia). We work online, before or after your move, and write to you in English.'
HERO=['In 2027, a single employee with no children who earns €80,000 pays €19,200 under the Beckham Law and about €23,300 under ordinary income tax in the Valencian Community. On €40,000, ordinary tax is cheaper. A freelancer with no expenses who invoices €3,000 a month before VAT keeps about €2,505 a month in the first year. See <a href="#amounts">what you would pay</a>.']
SEC=[
('amounts','What you would pay in Spain in 2027',
 P('Both tables are for a single person under 65 with no children and no other income, who lives in the Valencian Community all year and pays into Spanish Social Security.')+'\n    <h3 id="employee">If you are an employee</h3>\n'+
 tabla('en','t4','One year’s income tax for a remote employee, by salary',['Gross salary a year','Beckham Law','Ordinary tax'],SUELDO)+'\n'+
 N(f'Under the Beckham Law you pay {B(IRPF,"a93","24% of the whole salary")}, up to €600,000, for the year you become resident and the next five. Ordinary tax deducts your Social Security contributions and €2,000 of expenses, and applies {B(IRPF,"a63","the State scale")} and {B(VAL,"a2","the Valencian scale for 2027")}. The contributions reflect {B(RDL46,"a3","the increases already approved for 2027")}, including the higher maximum contribution base; the other rates are {B(COT,"a4","those of 2026")}, because the 2027 order has not been published yet. In this example the two cost the same at about €59,000.')+'\n'+
 P(f'A company that does not operate in Spain doesn’t have to withhold Spanish tax just because you work here from home (Directorate-General for Taxation, binding ruling V1339-26). In that case you pay the whole year’s tax with your return, the following spring. On €60,000 under ordinary tax, that is €14,528. {B(RIRPF,"a62","If you file on time, you can pay 60% then and 40% later in the year")}, with no interest. We tell you how much to put aside each month.')+'\n    <h3 id="freelance">If you are a freelancer</h3>\n'+
 tabla('en','t4','What a freelancer with no expenses keeps a month after Social Security and income tax',['Invoiced a month, ex VAT','You keep, first year','You keep, from the third year'],AUTO)+'\n'+
 N(f'These are 2027 monthly averages, with ordinary income tax and no expenses. The first year assumes the {B("BOE-A-2007-13409","a3-5","reduced contribution")}, €89.51 a month, and the {B(IRPF,"a32","20% reduction for new businesses")}. From the third year, the contributions used run from €303.61 to €547.32 a month, depending on the row.')+'\n'+
 P('Your own figures will differ if you have children, business expenses, investments or a home abroad, or if you live in another region. We do the calculation with your numbers and send it to you in writing before you decide.')),
('social-security','Which country’s Social Security you pay into',
 P('Where you work decides this, not where the company is or where you are paid. It is worth settling before you move, because the Beckham Law deadline and your registrations depend on it.')+'\n'+
 T('t2','Which Social Security covers you, by situation',['How you work','Where you are normally covered'],[
 ['Only from Spain, as an employee or freelancer',f'<a href="{UE}">In Spain</a>, even if your employer and all your clients are in another EU country'],
 ['Your employer in the EU, the EEA or Switzerland sends you here for up to 24 months','At home, if the conditions are met. An A1 certificate proves it'],
 ['Partly in Spain and partly in your employer’s country, within the EU, the EEA or Switzerland',f'Under 25% of your time in Spain, in your employer’s country. From 25% to just under 50%, you can stay covered there {D("BOE-A-2023-17874","if you apply and both countries have signed the telework agreement")}. Otherwise, in Spain'],
 ['Freelance in Spain and in another of those countries','In Spain, if you live here and do a substantial part of your work here, as a guide 25% or more'],
 ['Your employer or your business is in the UK, the US or another country with an agreement with Spain','If you move on your own initiative and work only from here, normally in Spain. If your employer sends you for a limited time, you may stay covered at home with a certificate. We check the agreement that applies'],
 ['The country has no agreement with Spain','In Spain for the work you do here, and possibly in the other country as well'],
 ])+'\n'+
 P(f'If you are an employee covered in Spain, your employer has to register with Spanish Social Security, {B(RGA,"a32","register you before your first day")} and pay contributions every month. It doesn’t need an office or a company here. We can do all of that for it: see our <a href="payroll-employer-registration-service-spain.html">payroll and employer registration service</a>.')),
('filing','What you file and by when',
 T('t3','What a remote worker files in Spain, and when',['What','When it applies','Deadline'],[
 ['Your Social Security registration','If you are covered in Spain',f'{B(RGA,"a32","Before you start and no more than 60 days ahead")}. Your employer applies for it or, if you are a freelancer, you do'],
 ['Form 036, the tax registration','Freelancers',f'{B(CENSO,"a9","Before you start")}'],
 ['Form 149, to opt for the Beckham Law','If you qualify and it suits you',f'{B(RIRPF,"a116","Six months")} from the start date in your Spanish registration or, if you stay covered at home, in your A1 or equivalent'],
 ['Forms 303 (VAT) and 130 (income tax)','Freelancers, depending on the activity and the clients','1 to 20 April, July and October, and 1 to 30 January'],
 ['Renta, the ordinary income tax return','For each year you are tax resident, outside the Beckham Law','April to June of the following year'],
 ['Form 151, the return under the Beckham Law','Every year on the regime, instead of the Renta','The same dates as the Renta'],
 ])+'\n'+
 P(f'You are tax resident for the whole year if you spend {B(IRPF,"a9","more than 183 days")} here in it, or if your main work or business is here. If you are resident that year, ordinary tax covers your income from anywhere in the world, including what you earned before you moved. A few days can decide which country taxes a whole year: see <a href="spanish-tax-residence-service.html">how we check your tax residence</a>. The Basque Country and Navarre have their own forms and deadlines.')),
('service','Typical situations',
 T('t2','Your situation and what we do',['Your situation','What we do'],[
 ['You haven’t moved yet','We compare moving dates, tell you from when you would be resident and calculate what you would pay, with and without the Beckham Law'],
 ['You are an employee and your company has no office in Spain','We check who has to pay your contributions. If it is Spain, we explain to your company what it has to do and handle it if it hires us'],
 ['You also work some days at your employer’s premises abroad','That country can generally tax your pay for those days. We claim that tax against your Spanish tax, up to the legal limit. If you want the Beckham Law as a remote worker, tell us first: the law requires the work to be done only by online means'],
 ['Your company suggests you invoice it instead','An invoice doesn’t turn a job into freelance work. We look at the contract and how you really work before anyone registers'],
 ['You are a freelancer',f'We register you, apply for the reduced contribution and prepare your quarterly returns. See our <a href="autonomo-registration-service-spain.html">autónomo registration service</a>'],
 ['You want the Beckham Law as a freelancer',f'Having clients abroad is not enough. You need {B(IRPF,"a93","an activity classed as entrepreneurial")}, or highly qualified work for start-ups or in training, research, development or innovation that brings in more than 40% of your work and business income'],
 ['Your partner or children are coming too','We check whether each of them can opt for the Beckham Law as well. See our <a href="beckham-regime-application-service-spain.html">Beckham Law service</a>'],
 ['Your employer still withholds tax in its own country','If you are resident here and work only from here, you may have to claim that tax back there: Spain doesn’t credit tax the other country wasn’t entitled to under the treaty. We prepare the Spanish side and tell you what to ask for'],
 ['You keep accounts, investments or a home abroad','We check whether you have to file <a href="modelo-720-filing-service-spain.html">Form 720</a>, by 31 March'],
 ])),
('visa','The digital nomad visa and your taxes',
 P(f'EU, EEA and Swiss citizens don’t need it, but {B(RD240,"a7","they register with the Central Register of Foreign Nationals")} within three months if they are staying longer. For everyone else, {B(EMP,"a7-2","the international telework permit")} lets you live in Spain while you work online for companies outside it. Employees can only work for companies abroad. Freelancers can also work for a company in Spain, up to 20% of their activity.',
   f'On top of {B(EMP,"a62","the general requirements")}, such as a clean criminal record, health insurance and sufficient means, you need a recognised degree or vocational or business school qualification, or at least three years’ experience. {B(EMP,"a7-3","The company must have been active for at least a year, and you must have worked with it for at least three months")}. {B(EMP,"a7-4","The visa lasts up to a year")}; the residence permit, {B(EMP,"a7-5","up to three, renewable for two at a time")}.',
   'The permit doesn’t settle your tax residence, your Social Security or the Beckham Law. We handle those, and the deadlines start to run in the first few months.')),
('late','If you are already working from Spain',
 P(f'Tell us the date you arrived and the date you started working here. If the six months for the Beckham Law have passed, you can no longer opt in, and we prepare your <a href="spanish-income-tax-return-service-foreign-residents.html">ordinary Spanish return</a>. If a registration is missing, we file it and work out what is owed.',
   f'We also file <a href="regularising-taxes-spain-foreigner.html">overdue returns</a>. If tax is due and you file before the Tax Agency formally notifies you of any action covered by {B(LGT,"a27","article 27.1 of the General Tax Act")}, you pay a surcharge instead of a penalty: 1% plus 1% for each full month, or 15% plus interest after twelve months.')),
('how','How we work',
 L('ol',['You send us a short summary. We agree the work and our fee before starting.',
 'We check your tax residence, your Social Security and the Beckham Law, and send you our conclusions and the calculation in writing.',
 'We send you the authorisation for the Tax Agency to sign and email back, and explain which authorisation Social Security needs.',
 'We file the registrations and returns. You see each figure before we file it and receive a copy and the filing receipt.'])),
('what-we-need','What we need from you',
 L('ul',['your nationality, where you live now and the date you move or moved to Spain;','whether you are an employee or a freelancer, and the countries of your employer or clients;','your income, and the days you work in each country;','your contract or telework agreement, and your A1 or equivalent if you have one;','who is moving with you, and where you were tax resident in the last five years.'])+'\n'+
 P('A few lines are enough to start. Identity documents can wait until we tell you how to send them. For the rules in more detail, read our guide to <a href="remote-work-spain-foreign-employer.html">working from Spain for a foreign employer</a>.')),
('who','Who handles your case',
 P('<a href="who-handles-your-case.html">Jose Vicente Díaz Madrid</a> runs Grupo Avanza Consultores and deals with your case himself, in written English. He holds a Spanish university diploma in Business Studies (Diplomado en Ciencias Empresariales) and has more than 20 years of experience in accounting and administration, with his own practice since 2011.')),
]
IDFAQ='faq'; HFAQ='Questions about working remotely from Spain'
FAQ=[
('Who can handle my taxes if I work remotely from Spain?','Grupo Avanza Consultores, a tax and accounting advisory firm in Paterna (Valencia). We work out where you pay tax and Social Security, check the Beckham Law, register you if needed and file your Spanish returns. We work online and write to you in English.'),
('How much tax does a digital nomad pay in Spain?','An employee on the Beckham Law pays 24% of the salary, up to €600,000 a year. Under ordinary income tax, a single person with no children in the Valencian Community pays about €7,567 on €40,000 and €23,341 on €80,000 in 2027. A freelancer who invoices €3,000 a month with no expenses keeps about €2,505 a month in the first year.'),
('Can a digital nomad use the Beckham Law?','Employees can, if they do their job entirely online, weren’t tax resident in Spain in the five tax years before the year of the move, have no permanent establishment here and file Form 149 within six months. You don’t need the visa: an EU citizen who works remotely can qualify too. Freelancers only qualify with an activity classed as entrepreneurial, or with certain highly qualified work.'),
('My employer has no office in Spain. Who pays Social Security?','If you work only from Spain and moved on your own initiative, Spanish Social Security normally applies, and your employer has to register here and pay contributions. It doesn’t need an office in Spain. If it sends you here for a limited time, you may stay covered at home with an A1 or equivalent certificate.'),
('Does the digital nomad visa settle my taxes?','No. It lets you live here and work remotely. Your tax residence, the Beckham Law, Social Security and your returns are separate, and each has its own deadline.'),
('I’ll spend less than 183 days in Spain. Do I pay tax here?',f'Perhaps. Pay for work done in Spain {B("BOE-A-2004-4527","a13","counts as Spanish income")} even if you aren’t resident, although a tax treaty may exempt it. Fewer than 183 days doesn’t rule out residence either, if your main work or business is here. We check both with your dates.'),
('How much does the service cost?','It depends on whether you need only an analysis, or the registrations and returns as well, and on how many people are moving. We give you a price in writing before we start.'),
]
IDCTA='contact'; HCTA='Tell us about your move'
PCTA='Tell us where you live now, whether you are an employee or a freelancer, where your employer or clients are, when you move and roughly what you earn. We reply in writing with a quote.'
