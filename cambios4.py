# 25/12/2026, noche · repaso de Sonnet: requisitos generales del visado (Ley 14/2013, 62.3) y trabajo solo por medios telemáticos (LIRPF 93.1.b.1.º)
def ap(f,L):
    s=open(f,encoding='utf-8').read()
    for a,b in L:
        assert s.count(a)==1,(f,s.count(a),a); s=s.replace(a,b)
    open(f,'w',encoding='utf-8').write(s)
ap('t_es.py',[("En tu Renta descontamos ese impuesto, con el límite legal'","En tu Renta descontamos ese impuesto, con el límite legal. Si quieres la Ley Beckham por teletrabajo, dínoslo antes: la ley pide trabajar solo por medios telemáticos'"),
 ("Hace falta un título universitario,",'Además de {B(EMP,"a62","los requisitos generales")}, como no tener antecedentes penales y contar con seguro médico y recursos suficientes, hace falta un título universitario,')])
ap('t_en.py',[("We claim that tax against your Spanish tax, up to the legal limit'","We claim that tax against your Spanish tax, up to the legal limit. If you want the Beckham Law as a remote worker, tell us first: the law requires the work to be done only by online means'"),
 ("You need a recognised degree",'On top of {B(EMP,"a62","the general requirements")}, such as a clean criminal record, health insurance and sufficient means, you need a recognised degree')])
ap('t_de.py',[("In der spanischen Erklärung rechnen wir diese Steuer an, bis zum Höchstbetrag'","In der spanischen Erklärung rechnen wir diese Steuer an, bis zum Höchstbetrag. Möchten Sie die Beckham-Regelung als Telearbeiter, sprechen Sie uns vorher an: Das Gesetz verlangt, dass ausschließlich über digitale Mittel gearbeitet wird'")])
ap('t_fr.py',[("Nous imputons cet impôt sur l’impôt espagnol, dans la limite prévue par la loi'","Nous imputons cet impôt sur l’impôt espagnol, dans la limite prévue par la loi. Si vous voulez la loi Beckham au titre du télétravail, dites-le-nous avant : la loi exige de travailler uniquement par des moyens informatiques et télématiques'")])
ap('t_ru.py',[("В испанской декларации мы зачтём его в пределах, установленных законом'","В испанской декларации мы зачтём его в пределах, установленных законом. Если вы хотите закон Бекхэма как удалённый работник, скажите нам заранее: закон требует работать только через интернет и компьютерные средства'"),
 ("Нужен диплом признанного вуза,",'Кроме {B(EMP,"a62","общих условий")}, таких как отсутствие судимости, медицинская страховка и достаточные средства, нужен диплом признанного вуза,')])
