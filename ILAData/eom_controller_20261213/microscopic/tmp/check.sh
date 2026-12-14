set -e
python -B tmp/package.py
root="$PWD"
cd tmp/reproduction/eom_controller_20261213/microscopic
export MPLBACKEND=Agg
for script in mechanisms.py electrodes.py wide/inventory.py wide/interference.py wide/joint.py crosspaths/overlap.py ../physical_note/figures.py; do
  echo "$script"
  python -B "$script" > /dev/null
done
cp ../physical_note/figures/burst.pdf figures/burst.pdf
tectonic --only-cached microscopic.tex > /dev/null 2>&1
/usr/bin/pdfinfo microscopic.pdf | grep Pages
for file in poles.csv cancellations.csv damping.csv electrode_test.csv wide/{terms.tex,joint_poles.csv,joint_zeros.csv,zero_contributions.csv}; do
 cmp "$file" "$root/$file"
done
/usr/bin/pdftotext microscopic.pdf rebuilt.txt
/usr/bin/pdftotext "$root/microscopic.pdf" original.txt
diff -q original.txt rebuilt.txt
echo 'Package verification passed'
