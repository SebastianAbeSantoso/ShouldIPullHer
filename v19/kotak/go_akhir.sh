B=/content/kotak; Q=/content/soal_akhir.json; export BOX=$B PYTHONUNBUFFERED=1; cd $B
sha256sum -c --quiet SHA256SUMS || { echo STOPPED frozen files differ; exit 1; }
echo "$(cat SOAL_SHA256)  $Q" | sha256sum -c --quiet || { echo STOPPED questions differ; exit 1; }
cp $Q $B/soal_dasar.json
SNAPSHOT=2026-12-22 python run_base.py $B/start18.py /content/p-n.json > /content/p-n.log 2>&1 || { echo STOPPED base; tail -5 /content/p-n.log; exit 1; }
python run_skor_dua.py /content/skor.json periksa.json skor_lama.json && python run_merged.py /content/skor.json /content/p-m.json && python siapkan_akhir.py /content/p-n.json /content/p-m.json $Q /content/p-akhir.json || { echo STOPPED search; exit 1; }
python run_akhir.py $Q /content/p-akhir.json /content/hasil-akhir && echo CHAIN-DONE
