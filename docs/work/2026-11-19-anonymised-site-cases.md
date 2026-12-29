# Anonymised site replay cases - 19 November 2026

Companion to [the validation receipt](https://github.com/Chain-Frost/pyrorb/blob/0803f2320816e552b772ec046790419e91dc2213/docs/work/2026-11-19-anonymised-site-validation.md). These are diagnostic comparisons against archived RORBwin output, not accepted original CMD cases. Case/model/site IDs have no geographical meaning. No physical names, source paths or input arrays are published.

Errors are normalised by the native peak. Signed peak and physical trapezoidal-volume differences are candidate minus native. A zero native denominator is undefined. Index differences retain sample order; native clock labels were not shifted. The earliest printed maximum can have ties; index equality alone is not unique peak-time acceptance. Strict print status uses the existing half-last-printed-unit comparator, without relaxed tolerances.

| Case | Set | Model | Site | Print budget | Max Q error / native peak % | RMS / native peak % | Signed peak % | Signed physical volume % | Peak index difference |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| C001 | B | M16 | P01 | difference | 0.0312903 | 0.004292126 | 0.02442831 | -0.000212933 | 0 |
| C002 | B | M16 | P01 | difference | 0.03357211 | 0.004127456 | 0.02774916 | -0.0003901409 | 0 |
| C003 | B | M15 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C003 | B | M15 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C004 | A | M02 | P01 | difference | 0.123323 | 0.02524118 | -0.1178503 | -0.1055426 | 0 |
| C004 | A | M02 | P02 | difference | 0.1398674 | 0.03473679 | -0.1365142 | -0.1121997 | 0 |
| C005 | A | M02 | P01 | difference | 0.09686974 | 0.01413856 | -0.09179839 | -0.09099862 | 0 |
| C005 | A | M02 | P02 | difference | 0.1074876 | 0.01737863 | -0.1041351 | -0.09082381 | 0 |
| C006 | A | M02 | P01 | difference | 0.02953634 | 0.005283124 | -0.02815284 | -0.0342028 | 0 |
| C006 | A | M02 | P02 | difference | 0.03446338 | 0.007074296 | -0.03023342 | -0.03437524 | 0 |
| C007 | A | M02 | P01 | difference | 0.03231798 | 0.004233881 | -0.03231798 | -0.04090479 | 0 |
| C007 | A | M02 | P02 | difference | 0.03329198 | 0.005309393 | -0.03329198 | -0.0410551 | 0 |
| C008 | A | M02 | P01 | difference | 0.07684563 | 0.008617471 | -0.06995765 | -0.06564225 | 0 |
| C008 | A | M02 | P02 | difference | 0.07999216 | 0.009326349 | -0.07999216 | -0.06579143 | 0 |
| C009 | A | M02 | P01 | difference | 0.02360257 | 0.002470514 | -0.02360257 | -0.02127773 | 0 |
| C009 | A | M02 | P02 | difference | 0.02584889 | 0.002790373 | -0.02584889 | -0.02160896 | 0 |
| C010 | A | M02 | P01 | difference | 0.1583342 | 0.01711897 | -0.1271331 | -0.1432226 | 0 |
| C010 | A | M02 | P02 | difference | 0.1562639 | 0.0192909 | -0.1562639 | -0.1439074 | 0 |
| C011 | A | M02 | P01 | difference | 0.08419066 | 0.007767354 | -0.0558246 | -0.08756478 | 0 |
| C011 | A | M02 | P02 | difference | 0.07898357 | 0.008194268 | -0.07898357 | -0.08800524 | 0 |
| C012 | A | M02 | P01 | difference | 0.1546047 | 0.0161261 | -0.1546047 | -0.1339205 | 0 |
| C012 | A | M02 | P02 | difference | 0.1614238 | 0.01706591 | -0.1614238 | -0.1343578 | 0 |
| C013 | A | M02 | P01 | difference | 0.03740557 | 0.003349993 | -0.03740557 | -0.03616105 | 0 |
| C013 | A | M02 | P02 | difference | 0.03848341 | 0.004040812 | -0.03571131 | -0.03655804 | 0 |
| C014 | A | M02 | P01 | difference | 2.757499 | 0.3107246 | -2.757499 | -2.293111 | 0 |
| C014 | A | M02 | P02 | difference | 2.886998 | 0.4424489 | -2.886998 | -2.297111 | 0 |
| C015 | A | M02 | P01 | match | 7.039215e-05 | 4.020054e-05 | 5.86908e-05 | 4.331433e-06 | 0 |
| C015 | A | M02 | P02 | match | 5.934697e-05 | 3.367257e-05 | -1.841849e-05 | -3.534275e-06 | 0 |
| C016 | A | M02 | P01 | match | 6.079356e-05 | 3.280147e-05 | -5.490197e-05 | 0.0001817168 | 0 |
| C016 | A | M02 | P02 | match | 5.243525e-05 | 2.995159e-05 | 2.104477e-06 | 0.0001310488 | 0 |
| C017 | A | M02 | P01 | match | 5.993816e-05 | 3.182759e-05 | -4.815583e-05 | 0.0001052892 | 0 |
| C017 | A | M02 | P02 | match | 5.124385e-05 | 3.110084e-05 | 1.713782e-05 | 2.74109e-05 | 0 |
| C018 | A | M02 | P01 | match | 7.160959e-05 | 2.8851e-05 | 1.185233e-05 | 0.000175445 | 0 |
| C018 | A | M02 | P02 | match | 6.632174e-05 | 2.892767e-05 | 4.558909e-05 | 0.0002565941 | 0 |
| C019 | A | M02 | P01 | match | 6.844464e-05 | 2.894231e-05 | -4.593974e-05 | 0.0003650064 | 0 |
| C019 | A | M02 | P02 | match | 5.457186e-05 | 2.457127e-05 | 4.067873e-05 | 0.0001102845 | 0 |
| C020 | A | M02 | P01 | match | 0.0001045503 | 3.580177e-05 | 3.573556e-06 | 0.0001439741 | 0 |
| C020 | A | M02 | P02 | match | 9.310645e-05 | 3.48876e-05 | -9.547221e-06 | 0.0002265664 | 0 |
| C021 | A | M02 | P01 | match | 0.0001081683 | 3.729283e-05 | -8.627679e-05 | 0.0006326784 | 0 |
| C021 | A | M02 | P02 | match | 8.985581e-05 | 3.285549e-05 | 2.726438e-05 | 0.0002797706 | 0 |
| C022 | A | M02 | P01 | match | 0.0003819538 | 0.0002259798 | -0.0001341556 | 0.0005834275 | 0 |
| C022 | A | M02 | P02 | match | 0.00036036 | 0.0002031651 | 0.0003294788 | -0.0003837576 | 0 |
| C023 | A | M02 | P01 | match | 7.378956e-05 | 3.977211e-05 | -6.803151e-05 | 0.0002125392 | 0 |
| C023 | A | M02 | P02 | match | 5.806803e-05 | 3.481756e-05 | 4.608644e-05 | 6.880977e-05 | 0 |
| C024 | A | M02 | P01 | match | 9.499563e-05 | 5.209374e-05 | 1.485032e-06 | 9.502362e-05 | 0 |
| C024 | A | M02 | P02 | match | 7.685471e-05 | 4.523228e-05 | 2.554314e-06 | 2.787569e-05 | 0 |
| C025 | A | M02 | P01 | match | 5.60706e-05 | 2.18897e-05 | -5.584019e-05 | 0.0001055606 | 0 |
| C025 | A | M02 | P02 | match | 0.0004377965 | 0.0001527616 | 0.0002942801 | 0.001333996 | 0 |
| C026 | A | M02 | P01 | match | 9.743468e-05 | 3.845113e-05 | -3.808338e-06 | 0.0001235228 | 0 |
| C026 | A | M02 | P02 | match | 7.571516e-05 | 3.50909e-05 | -5.100418e-05 | 0.000133873 | 0 |
| C027 | A | M02 | P01 | match | 0.0001393079 | 4.496944e-05 | -0.00011311 | 0.0001586643 | 0 |
| C027 | A | M02 | P02 | match | 0.0001055489 | 3.702117e-05 | 8.262798e-05 | 0.0003460004 | 0 |
| C028 | A | M02 | P01 | match | 0.0003581753 | 0.0001366561 | 0.0003503381 | 0.000667814 | 0 |
| C028 | A | M02 | P02 | match | 0.0002926512 | 0.0001095353 | 9.119837e-05 | 0.0001417143 | 0 |
| C029 | A | M02 | P01 | difference | 0.04266798 | 0.005079619 | -0.01939701 | -0.01320871 | 0 |
| C029 | A | M02 | P02 | difference | 0.02635143 | 0.005054273 | -0.02066801 | -0.01223779 | 0 |
| C030 | A | M02 | P01 | difference | 0.0225451 | 0.002165087 | -0.008578286 | -0.003248242 | 0 |
| C030 | A | M02 | P02 | difference | 0.01628548 | 0.002129961 | -0.01224345 | -0.00280813 | 0 |
| C031 | A | M02 | P01 | difference | 0.02269483 | 0.002314937 | -0.009078354 | 6.532361e-05 | 0 |
| C031 | A | M02 | P02 | difference | 0.01667591 | 0.002359067 | -0.009537527 | 0.0001044737 | 0 |
| C032 | A | M02 | P01 | difference | 0.016273 | 0.002134321 | -0.0004952875 | 0.006407081 | 0 |
| C032 | A | M02 | P02 | difference | 0.01597463 | 0.002437721 | -0.004271147 | 0.006598293 | 0 |
| C033 | A | M02 | P01 | difference | 0.007726345 | 0.0009728246 | 0.005886792 | 0.004523141 | 0 |
| C033 | A | M02 | P02 | difference | 0.006716749 | 0.0008903331 | 0.006716749 | 0.00440378 | 0 |
| C034 | A | M02 | P01 | difference | 0.02512467 | 0.002490929 | 0.02512467 | 0.03134561 | 0 |
| C034 | A | M02 | P02 | difference | 0.02300037 | 0.002391335 | 0.02300037 | 0.03229149 | 0 |
| C035 | A | M02 | P01 | difference | 0.02441094 | 0.002140231 | 0.02441094 | 0.02411778 | 0 |
| C035 | A | M02 | P02 | difference | 0.0238528 | 0.002497542 | 0.02271983 | 0.02550647 | 0 |
| C036 | A | M02 | P01 | difference | 0.003731157 | 0.000592627 | 0.003268834 | 0.006199875 | 0 |
| C036 | A | M02 | P02 | difference | 0.004017055 | 0.0006219659 | 0.004017055 | 0.007152582 | 0 |
| C037 | A | M02 | P01 | difference | 0.006501059 | 0.001351476 | 0.005604363 | 0.0115351 | 0 |
| C037 | A | M02 | P02 | difference | 0.007034295 | 0.001419351 | 0.006580623 | 0.01150232 | 0 |
| C038 | A | M02 | P01 | difference | 0.008553169 | 0.001660993 | 0.008553169 | 0.01712785 | 0 |
| C038 | A | M02 | P02 | difference | 0.008866525 | 0.001652411 | 0.008139133 | 0.0170376 | 0 |
| C039 | A | M02 | P01 | difference | 0.02307713 | 0.004529853 | 0.02194631 | 0.03808893 | 0 |
| C039 | A | M02 | P02 | difference | 0.02579412 | 0.004817228 | 0.02579412 | 0.03814936 | 0 |
| C040 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C040 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C041 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C041 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C042 | A | M02 | P01 | difference | 0.0182149 | 0.003149893 | -0.0182149 | -0.01767701 | 0 |
| C042 | A | M02 | P02 | difference | 0.02184026 | 0.004600837 | -0.0215828 | -0.0176263 | 0 |
| C043 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C043 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C044 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C044 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C045 | A | M02 | P01 | difference | 0.07402452 | 0.01153135 | -0.07402452 | -0.07260208 | 0 |
| C045 | A | M02 | P02 | difference | 0.08498957 | 0.01345429 | -0.08377666 | -0.07237088 | 0 |
| C046 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C046 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C047 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C047 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C048 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C048 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C049 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C049 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C050 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C050 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C051 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C051 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C052 | A | M02 | P01 | difference | 0.07591827 | 0.01257897 | -0.04817762 | -0.0711917 | 0 |
| C052 | A | M02 | P02 | difference | 0.07650048 | 0.01398354 | -0.07127397 | -0.07116106 | 0 |
| C053 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C053 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C054 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C054 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C055 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C055 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C056 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C056 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C057 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C057 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C058 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C058 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C059 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C059 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C060 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C060 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C061 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C061 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C062 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C062 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C063 | A | M02 | P01 | difference | 6.432523 | 1.462495 | -6.432523 | -5.426499 | 0 |
| C063 | A | M02 | P02 | difference | 6.648054 | 3.609013 | -6.581188 | -5.563342 | 1 |
| C064 | A | M02 | P01 | difference | 2.523751 | 0.5214309 | -2.523751 | -2.10062 | 0 |
| C064 | A | M02 | P02 | difference | 2.618666 | 1.258697 | -2.589249 | -2.137171 | 0 |
| C065 | A | M02 | P01 | difference | 0.1791683 | 0.03663246 | -0.156791 | -0.1661764 | 0 |
| C065 | A | M02 | P02 | difference | 0.2113475 | 0.07263151 | -0.2073735 | -0.1667634 | 0 |
| C066 | A | M02 | P01 | difference | 0.0265205 | 0.005329671 | -0.0265205 | -0.02300278 | 0 |
| C066 | A | M02 | P02 | difference | 0.02918588 | 0.01006597 | -0.02868621 | -0.02299927 | 0 |
| C067 | A | M02 | P01 | difference | 0.02939487 | 0.004980963 | -0.02939487 | -0.02904905 | 0 |
| C067 | A | M02 | P02 | difference | 0.03637793 | 0.008486917 | -0.03571728 | -0.02926535 | 0 |
| C068 | A | M02 | P01 | difference | 0.05232774 | 0.006876742 | -0.05232774 | -0.04476669 | 0 |
| C068 | A | M02 | P02 | difference | 0.05666532 | 0.01174156 | -0.05598653 | -0.0447631 | 0 |
| C069 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C069 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C070 | A | M02 | P01 | difference | 0.005532046 | 0.001185594 | 0.004559049 | 0.002863374 | 0 |
| C070 | A | M02 | P02 | difference | 0.02738297 | 0.003649495 | 0.004878555 | -0.003666321 | 0 |
| C071 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C071 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C072 | A | M02 | P01 | difference | 0.005874538 | 0.001276855 | 0.005792909 | 0.004988014 | 0 |
| C072 | A | M02 | P02 | difference | 0.006747412 | 0.001368562 | 0.006747412 | 0.004936037 | 0 |
| C073 | A | M02 | P01 | difference | 0.01609601 | 0.004065086 | -0.01280982 | -0.01332293 | 0 |
| C073 | A | M02 | P02 | difference | 0.01699089 | 0.007548485 | -0.01626225 | -0.01352758 | 0 |
| C074 | A | M02 | P01 | difference | 0.02718328 | 0.0063671 | -0.02381789 | -0.0231555 | 0 |
| C074 | A | M02 | P02 | difference | 0.02947238 | 0.01395514 | -0.02900478 | -0.02365987 | 0 |
| C075 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C075 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C076 | A | M02 | P01 | difference | 0.003629963 | 0.000800322 | 0.003629963 | 0.005284758 | 0 |
| C076 | A | M02 | P02 | difference | 0.004465768 | 0.0009397429 | 0.004271295 | 0.00527774 | 0 |
| C077 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C077 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C078 | A | M02 | P01 | difference | 0.01245535 | 0.003061894 | -0.007713419 | -0.009736694 | 0 |
| C078 | A | M02 | P02 | difference | 0.01247243 | 0.005315624 | -0.01199397 | -0.009842603 | 0 |
| C079 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C079 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C080 | A | M02 | P01 | difference | 0.01114051 | 0.001455272 | -0.004702144 | -0.005413012 | 0 |
| C080 | A | M02 | P02 | difference | 0.007455254 | 0.001743739 | -0.006478891 | -0.005319495 | 0 |
| C081 | A | M02 | P01 | difference | 0.05362452 | 0.01208382 | -0.04870509 | -0.04303303 | 0 |
| C081 | A | M02 | P02 | difference | 0.05346249 | 0.02753447 | -0.05274889 | -0.04378106 | 0 |
| C082 | A | M02 | P01 | difference | 0.006550077 | 0.000841133 | -0.002182493 | -0.003000552 | 0 |
| C082 | A | M02 | P02 | difference | 0.004499087 | 0.0009907952 | -0.003008001 | -0.003008433 | 0 |
| C083 | A | M02 | P01 | difference | 0.00615053 | 0.0007754731 | 0.001158381 | -0.00101444 | 0 |
| C083 | A | M02 | P02 | difference | 0.003523973 | 0.0007400729 | 0.0001897346 | -0.001040964 | 0 |
| C084 | A | M02 | P01 | difference | 0.004229019 | 0.0005987481 | 0.002796176 | 0.0006236905 | 0 |
| C084 | A | M02 | P02 | difference | 0.0027059 | 0.0005555503 | 0.0027059 | 0.0006658343 | 0 |
| C085 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C085 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C086 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C086 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C087 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C087 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C088 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C088 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C089 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C089 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C090 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C090 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C091 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C091 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C092 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C092 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C093 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C093 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C094 | A | M02 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C094 | A | M02 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C095 | A | M02 | P01 | difference | 0.2095785 | 0.0350224 | -0.2095785 | -0.1525634 | 0 |
| C095 | A | M02 | P02 | difference | 0.1934539 | 0.06801644 | -0.1913988 | -0.1532326 | 0 |
| C096 | A | M02 | P01 | difference | 0.01811587 | 0.003951894 | 0.01797385 | 0.01709073 | 0 |
| C096 | A | M02 | P02 | difference | 0.02179667 | 0.006772798 | 0.02145311 | 0.01718572 | 0 |
| C097 | A | M02 | P01 | difference | 0.02155013 | 0.003697293 | 0.02155013 | 0.02163174 | 0 |
| C097 | A | M02 | P02 | difference | 0.02688184 | 0.005856491 | 0.02550527 | 0.02165065 | 0 |
| C098 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C098 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C099 | A | M04 | P01 | match | 0.0004095629 | 0.0002242578 | -0.0002875141 | -0.0003579204 | 0 |
| C099 | A | M04 | P02 | match | 0.0004190075 | 0.0002292747 | -4.843693e-05 | 8.517502e-05 | 0 |
| C100 | A | M04 | P01 | match | 0.0004654799 | 0.0002581453 | -0.000423274 | -0.0003406492 | 0 |
| C100 | A | M04 | P02 | match | 0.0004728827 | 0.0002569621 | 0.0001152689 | 2.027248e-05 | 0 |
| C101 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C101 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C102 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C102 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C103 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C103 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C104 | A | M04 | P01 | match | 0.0001295744 | 5.075588e-05 | 7.36712e-05 | 0.00062007 | 0 |
| C104 | A | M04 | P02 | match | 0.0001336213 | 5.080057e-05 | 9.827722e-05 | 0.0007064274 | 0 |
| C105 | A | M04 | P01 | match | 0.0003221417 | 0.0001888918 | 0.0001630011 | 0.0002588548 | 0 |
| C105 | A | M04 | P02 | match | 0.0003200517 | 0.0001889358 | 4.054552e-05 | 0.0001734941 | 0 |
| C106 | A | M04 | P01 | match | 0.0002831431 | 0.0001215488 | -0.0001229328 | 0.0007260639 | 0 |
| C106 | A | M04 | P02 | match | 0.0002831892 | 0.0001230052 | -0.0002420759 | 0.0005404839 | 0 |
| C107 | A | M04 | P01 | match | 0.0003148491 | 0.0001469594 | -0.0001282215 | 0.0008106314 | 0 |
| C107 | A | M04 | P02 | match | 0.000322146 | 0.0001579978 | -0.0001679101 | 0.0006044155 | 0 |
| C108 | A | M04 | P01 | match | 7.814656e-05 | 3.414928e-05 | -5.362127e-05 | 8.968476e-05 | 0 |
| C108 | A | M04 | P02 | match | 7.877097e-05 | 3.330411e-05 | 2.482353e-05 | 0.0001087216 | 0 |
| C109 | A | M04 | P01 | match | 5.110489e-05 | 2.148436e-05 | -4.746942e-05 | 0.0001338809 | 0 |
| C109 | A | M04 | P02 | match | 5.126908e-05 | 2.263186e-05 | 4.335517e-05 | 0.0001384719 | 0 |
| C110 | A | M04 | P01 | match | 0.0001038927 | 3.754767e-05 | 3.90677e-05 | 0.0001168196 | 0 |
| C110 | A | M04 | P02 | match | 0.0001044112 | 3.813205e-05 | -9.55146e-05 | 0.0001479236 | 0 |
| C111 | A | M04 | P01 | match | 9.262604e-05 | 3.085834e-05 | 3.73999e-06 | 0.0001525198 | 0 |
| C111 | A | M04 | P02 | match | 9.626292e-05 | 3.214806e-05 | -3.236997e-05 | 0.0001814501 | 0 |
| C112 | A | M04 | P01 | match | 0.0003619986 | 0.0002159268 | 7.042826e-05 | 0.0001680554 | 0 |
| C112 | A | M04 | P02 | match | 0.000362543 | 0.0002174503 | 0.0003147039 | 0.0001726661 | 0 |
| C113 | A | M04 | P01 | match | 0.0003175311 | 0.0001483336 | 0.0002924787 | 0.0004175793 | 0 |
| C113 | A | M04 | P02 | match | 0.0003181445 | 0.0001400778 | -0.0003181445 | 0.0004155047 | 0 |
| C114 | A | M04 | P01 | match | 0.0003521296 | 0.0001484876 | 0.0001287077 | 0.000656913 | 0 |
| C114 | A | M04 | P02 | match | 0.000360047 | 0.000171974 | 0.0003109371 | 0.0004727494 | 0 |
| C115 | A | M04 | P01 | match | 8.988118e-05 | 3.934248e-05 | 8.891187e-05 | 9.989144e-05 | 0 |
| C115 | A | M04 | P02 | match | 8.945974e-05 | 3.744168e-05 | -5.002362e-05 | 6.429332e-05 | 0 |
| C116 | A | M04 | P01 | match | 5.925821e-05 | 2.375072e-05 | -9.731553e-06 | 1.170221e-05 | 0 |
| C116 | A | M04 | P02 | match | 6.002532e-05 | 2.565764e-05 | -2.051236e-05 | 5.37724e-05 | 0 |
| C117 | A | M04 | P01 | match | 0.0001187349 | 4.024528e-05 | 6.345281e-05 | 0.0001255788 | 0 |
| C117 | A | M04 | P02 | match | 0.000118374 | 4.269635e-05 | 7.279088e-05 | 7.89419e-05 | 0 |
| C118 | A | M04 | P01 | match | 0.0001103001 | 3.779527e-05 | 6.63332e-05 | 0.000242296 | 0 |
| C118 | A | M04 | P02 | match | 0.0001102436 | 4.121961e-05 | -5.804109e-05 | 0.0001908518 | 0 |
| C119 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C119 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C120 | A | M04 | P01 | match | 0.001408 | 0.0007884516 | -0.0003991984 | -0.0004371944 | 0 |
| C120 | A | M04 | P02 | match | 0.001472796 | 0.0008039966 | -0.0004319376 | -0.0003714694 | 0 |
| C121 | A | M04 | P01 | match | 0.0006019146 | 0.0003188627 | -0.0003346723 | -0.0007063071 | 0 |
| C121 | A | M04 | P02 | match | 0.0006125816 | 0.0003299894 | -7.544224e-05 | 0.0001854327 | 0 |
| C122 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C122 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C123 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C123 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C124 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C124 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C125 | A | M04 | P01 | match | 0.0001650206 | 6.399627e-05 | -6.357142e-05 | 0.0006227625 | 0 |
| C125 | A | M04 | P02 | match | 0.0001724964 | 6.438776e-05 | 3.397846e-05 | 0.0007299819 | 0 |
| C126 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C126 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C127 | A | M04 | P01 | match | 0.0003974748 | 0.0002429133 | 0.0002093211 | 0.0001887807 | 0 |
| C127 | A | M04 | P02 | match | 0.0003937908 | 0.0002416883 | 0.0003902278 | 4.300074e-05 | 0 |
| C128 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C128 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C129 | A | M04 | P01 | match | 0.0004857212 | 0.0002208401 | -9.483225e-05 | 0.0005850631 | 0 |
| C129 | A | M04 | P02 | match | 0.0004833535 | 0.0002211171 | -0.000327069 | 0.0006686702 | 0 |
| C130 | A | M04 | P01 | match | 9.164866e-05 | 5.130188e-05 | 6.008129e-05 | 8.670946e-06 | 0 |
| C130 | A | M04 | P02 | match | 0.0001007336 | 5.700555e-05 | -2.042056e-05 | 2.764457e-06 | 0 |
| C131 | A | M04 | P01 | match | 0.0001287468 | 7.380079e-05 | 0.0001168408 | 1.810738e-06 | 0 |
| C131 | A | M04 | P02 | match | 0.0001687537 | 9.714851e-05 | -0.0001389444 | 1.161075e-05 | 0 |
| C132 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C132 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C133 | A | M04 | P01 | match | 0.0002971115 | 0.00013148 | -0.0001967113 | 0.0003702514 | 0 |
| C133 | A | M04 | P02 | match | 0.0002950558 | 0.000138127 | 0.0002750644 | 0.00051255 | 0 |
| C134 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C134 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C135 | A | M04 | P01 | match | 7.352491e-05 | 4.089773e-05 | 5.810441e-05 | 3.766769e-07 | 0 |
| C135 | A | M04 | P02 | match | 7.40191e-05 | 4.370366e-05 | 7.270773e-05 | 3.176802e-06 | 0 |
| C136 | A | M04 | P01 | match | 7.327766e-05 | 4.263839e-05 | -8.713657e-06 | 9.437105e-07 | 0 |
| C136 | A | M04 | P02 | match | 0.0001214628 | 6.948907e-05 | -8.980856e-05 | -1.817047e-06 | 0 |
| C137 | A | M04 | P01 | match | 5.80199e-05 | 3.255788e-05 | 5.230282e-05 | 1.943768e-05 | 0 |
| C137 | A | M04 | P02 | match | 5.876145e-05 | 3.19132e-05 | -1.240711e-05 | -7.337962e-07 | 0 |
| C138 | A | M04 | P01 | match | 0.0002150257 | 0.000123166 | 0.0001307847 | -3.932273e-05 | 0 |
| C138 | A | M04 | P02 | match | 0.0002948882 | 0.0001739594 | 0.0001164005 | -4.327608e-05 | 0 |
| C139 | A | M04 | P01 | match | 0.0003723843 | 0.0001940155 | 0.0003354119 | 0.0002162412 | 0 |
| C139 | A | M04 | P02 | match | 0.0003786774 | 0.0002194955 | -0.0003683551 | -0.0001179543 | 0 |
| C140 | A | M04 | P01 | match | 0.0003139817 | 0.0001780685 | -0.0001239793 | -8.816923e-05 | 0 |
| C140 | A | M04 | P02 | match | 0.0003257293 | 0.0001818545 | -0.0002109598 | 0.0001531136 | 0 |
| C141 | A | M04 | P01 | match | 0.0002841186 | 0.0001666301 | -0.0002770729 | 0.0003433318 | 0 |
| C141 | A | M04 | P02 | match | 0.0002855094 | 0.0001697061 | 0.0002805989 | 0.0003347956 | 0 |
| C142 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C142 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C143 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C143 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C144 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C144 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C145 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C145 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C146 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C146 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C147 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C147 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C148 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C148 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C149 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C149 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C150 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C150 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C151 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C151 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C152 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C152 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C153 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C153 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C154 | A | M04 | P01 | match | 0.0003870743 | 0.0002120828 | 9.457585e-05 | -1.586206e-05 | 0 |
| C154 | A | M04 | P02 | match | 0.0004694611 | 0.0002592958 | 0.0002123638 | -0.0001509305 | 0 |
| C155 | A | M04 | P01 | match | 0.0002677819 | 0.0001101263 | -4.134328e-06 | 0.0005726002 | 0 |
| C155 | A | M04 | P02 | match | 0.0002582517 | 0.0001088621 | 9.015925e-05 | 0.000312248 | 0 |
| C156 | A | M04 | P01 | match | 8.970032e-05 | 3.47848e-05 | -2.127983e-05 | 9.103848e-05 | 0 |
| C156 | A | M04 | P02 | match | 8.911976e-05 | 3.45359e-05 | -3.960525e-05 | 0.0001021422 | 0 |
| C157 | A | M04 | P01 | match | 0.0002041727 | 7.161376e-05 | -9.717738e-05 | 0.000260979 | 0 |
| C157 | A | M04 | P02 | match | 0.0002050425 | 7.921167e-05 | 0.000130265 | 0.0003014779 | 0 |
| C158 | A | M04 | P01 | match | 0.0002768005 | 8.749531e-05 | 0.0002754301 | 0.0007346432 | 0 |
| C158 | A | M04 | P02 | match | 0.0002796505 | 8.963562e-05 | -0.0002651287 | 0.0004709245 | 0 |
| C159 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C159 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C160 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C160 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C161 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C161 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C162 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C162 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C163 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C163 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C164 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C164 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C165 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C165 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C166 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C166 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C167 | A | M04 | P01 | match | 5.457295e-05 | 3.203615e-05 | -5.448609e-05 | 3.206023e-05 | 0 |
| C167 | A | M04 | P02 | match | 5.436297e-05 | 3.09894e-05 | 5.097521e-05 | 6.486656e-06 | 0 |
| C168 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C168 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C169 | A | M04 | P01 | match | 7.221798e-05 | 3.948062e-05 | -2.01212e-05 | 0.000132214 | 0 |
| C169 | A | M04 | P02 | match | 7.158558e-05 | 3.949798e-05 | -4.182664e-05 | 7.524381e-05 | 0 |
| C170 | A | M04 | P01 | match | 0.0001017655 | 6.020016e-05 | 9.000489e-05 | 2.174197e-06 | 0 |
| C170 | A | M04 | P02 | match | 0.0001117095 | 6.36772e-05 | -2.81508e-05 | 5.194496e-06 | 0 |
| C171 | A | M04 | P01 | match | 0.0001396095 | 7.743489e-05 | -5.67046e-05 | -1.005888e-05 | 0 |
| C171 | A | M04 | P02 | match | 0.0001825866 | 0.00010449 | 0.000153781 | -1.307805e-06 | 0 |
| C172 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C172 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C173 | A | M04 | P01 | match | 0.000373166 | 0.0001749197 | 0.0002987729 | 0.000593455 | 0 |
| C173 | A | M04 | P02 | match | 0.0003703951 | 0.0001664569 | -0.0001951778 | 0.0006320541 | 0 |
| C174 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C174 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C175 | A | M04 | P01 | match | 7.9315e-05 | 4.527192e-05 | -6.50459e-05 | -5.57287e-06 | 0 |
| C175 | A | M04 | P02 | match | 8.144307e-05 | 4.15411e-05 | -1.518379e-06 | -1.213014e-05 | 0 |
| C176 | A | M04 | P01 | match | 8.295506e-05 | 4.89663e-05 | -1.97276e-06 | -1.205718e-05 | 0 |
| C176 | A | M04 | P02 | match | 0.0001383342 | 8.129232e-05 | -3.907966e-05 | 4.688643e-06 | 0 |
| C177 | A | M04 | P01 | match | 7.075573e-05 | 3.919693e-05 | 4.499349e-05 | -1.214549e-05 | 0 |
| C177 | A | M04 | P02 | match | 7.132416e-05 | 4.094306e-05 | 5.283899e-05 | 7.479726e-05 | 0 |
| C178 | A | M04 | P01 | match | 0.0002448499 | 0.0001372974 | 4.535172e-05 | 6.256017e-05 | 0 |
| C178 | A | M04 | P02 | match | 0.0003415048 | 0.0001999873 | 0.0003407882 | 3.830227e-05 | 0 |
| C179 | A | M04 | P01 | match | 0.0004409217 | 0.0002646927 | -0.0003914147 | 0.0003392433 | 0 |
| C179 | A | M04 | P02 | match | 0.000445416 | 0.0002383932 | 6.531026e-06 | -3.013725e-05 | 0 |
| C180 | A | M04 | P01 | match | 0.0003869651 | 0.0002190716 | -0.0003704189 | 1.032224e-05 | 0 |
| C180 | A | M04 | P02 | match | 0.0004051923 | 0.0002296065 | 0.0003891084 | 3.168943e-05 | 0 |
| C181 | A | M04 | P01 | match | 0.0003536945 | 0.0002133665 | -0.0001016983 | 0.0003325856 | 0 |
| C181 | A | M04 | P02 | match | 0.0003555897 | 0.0002154062 | 2.027891e-05 | 0.0001247651 | 0 |
| C182 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C182 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C183 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C183 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C184 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C184 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C185 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C185 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C186 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C186 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C187 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C187 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C188 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C188 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C189 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C189 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C190 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C190 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C191 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C191 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C192 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C192 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C193 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C193 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C194 | A | M04 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C194 | A | M04 | P02 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C195 | D | M18 | P01 | match | 0.0002801099 | 0.0001050239 | -0.0002617985 | 0.00080671 | 0 |
| C196 | D | M18 | P01 | match | 0.000129792 | 6.051914e-05 | -5.08535e-05 | 0.0002261428 | 0 |
| C197 | D | M18 | P01 | match | 0.0004931283 | 0.0002029194 | 0.000489899 | 0.001400797 | 0 |
| C198 | D | M18 | P01 | match | 0.0001155442 | 4.940197e-05 | 0.0001126399 | 0.0001376944 | 0 |
| C199 | D | M18 | P01 | match | 0.0001607529 | 5.63928e-05 | 0.0001437608 | 0.0005526088 | 0 |
| C200 | D | M18 | P01 | match | 5.5162e-05 | 2.449831e-05 | -1.47273e-05 | 0.0001160858 | 0 |
| C201 | D | M18 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C202 | D | M18 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C203 | D | M18 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C204 | D | M18 | P01 | match | 7.584441e-05 | 3.798244e-05 | -5.982267e-05 | 0.0001778735 | 0 |
| C205 | D | M18 | P01 | match | 0.0002782215 | 0.0001108702 | -0.0001129995 | 0.001389017 | 0 |
| C206 | D | M18 | P01 | match | 0.0004010559 | 0.0001303107 | 0.0003351892 | 0.0001015626 | 0 |
| C207 | D | M18 | P01 | match | 0.0004491473 | 0.0001431192 | -0.0003746776 | 0.001500749 | 0 |
| C208 | D | M18 | P01 | match | 0.0001124876 | 4.701643e-05 | -0.0001010128 | 0.0004247734 | 0 |
| C209 | D | M18 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C210 | D | M18 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C211 | D | M18 | P01 | match | 0.0001533609 | 7.291895e-05 | -6.773193e-05 | -3.116829e-05 | 0 |
| C212 | D | M18 | P01 | match | 8.727528e-05 | 3.94592e-05 | 8.458542e-05 | 6.791877e-06 | 0 |
| C213 | D | M18 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C214 | D | M18 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C215 | D | M18 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C216 | D | M18 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C217 | D | M18 | P01 | match | 0.0001270324 | 6.602183e-05 | 0.0001049598 | 0.00013457 | 0 |
| C218 | D | M18 | P01 | match | 0.0006908327 | 0.0003692384 | 0.0004179145 | 8.034529e-05 | 0 |
| C219 | D | M18 | P01 | match | 0.0001623968 | 8.61631e-05 | 4.144682e-05 | 0.0003767418 | 0 |
| C220 | D | M18 | P01 | match | 7.024649e-05 | 3.546156e-05 | 1.909987e-05 | 0.0001914012 | 0 |
| C221 | D | M18 | P01 | match | 5.905592e-05 | 3.037261e-05 | 4.736959e-05 | 0.0002076458 | 0 |
| C222 | D | M18 | P01 | match | 0.000154753 | 7.702155e-05 | -5.46337e-05 | 0.0005206436 | 0 |
| C223 | D | M18 | P01 | match | 7.43586e-05 | 3.070234e-05 | -6.854502e-05 | 0.0005736496 | 0 |
| C224 | D | M18 | P01 | match | 0.0003203965 | 0.0001341981 | 1.365125e-05 | 0.0006578309 | 0 |
| C225 | D | M18 | P01 | match | 7.199405e-05 | 2.934391e-05 | 2.44314e-05 | 0.0003207955 | 0 |
| C226 | D | M18 | P01 | match | 0.00763888 | 0.00314984 | 0.003392168 | 0.008771662 | 0 |
| C227 | D | M19 | P01 | difference | 0.0002799418 | 0.0001047812 | 3.259418e-05 | 0.0004196276 | 0 |
| C228 | D | M19 | P01 | match | 0.0001290285 | 5.763283e-05 | -1.631892e-05 | 0.000457949 | 0 |
| C229 | D | M19 | P01 | match | 5.191063e-05 | 2.411218e-05 | 2.408775e-05 | 0.0001627349 | 0 |
| C230 | D | M19 | P01 | match | 0.0001166671 | 4.706595e-05 | 3.089715e-05 | 0.0003221233 | 0 |
| C231 | D | M19 | P01 | difference | 0.0001729281 | 5.904019e-05 | -4.668514e-05 | 0.0003982723 | 0 |
| C232 | D | M19 | P01 | match | 5.575242e-05 | 2.454068e-05 | 1.463374e-05 | 5.797422e-05 | 0 |
| C233 | D | M19 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C234 | D | M19 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C235 | D | M19 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C236 | D | M19 | P01 | match | 7.32383e-05 | 3.609152e-05 | 3.371711e-05 | 0.0002465881 | 0 |
| C237 | D | M19 | P01 | match | 0.0002741819 | 0.0001100169 | -0.0002715869 | 0.001376584 | 0 |
| C238 | D | M19 | P01 | match | 0.0004288761 | 0.0001381903 | -0.000103328 | 0.001043169 | 0 |
| C239 | D | M19 | P01 | match | 0.0004495617 | 0.0001326188 | -0.0001718063 | 0.001935239 | 0 |
| C240 | D | M19 | P01 | match | 0.000113463 | 4.558279e-05 | 9.765152e-05 | 0.0002335383 | 0 |
| C241 | D | M19 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C242 | D | M19 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C243 | D | M19 | P01 | match | 0.0001417976 | 6.892912e-05 | -9.416707e-05 | -4.799616e-05 | 0 |
| C244 | D | M19 | P01 | difference | 8.434768e-05 | 3.812187e-05 | -6.83507e-05 | -1.364603e-05 | 0 |
| C245 | D | M19 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C246 | D | M19 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C247 | D | M19 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C248 | D | M19 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
| C249 | D | M19 | P01 | difference | 0.0001196694 | 6.224853e-05 | -0.000107679 | 4.786267e-05 | 0 |
| C250 | D | M19 | P01 | match | 0.000627224 | 0.0003277681 | -0.0003694778 | 2.192436e-05 | 0 |
| C251 | D | M19 | P01 | match | 0.000149777 | 7.811796e-05 | 8.833063e-05 | 0.0003589489 | 0 |
| C252 | D | M19 | P01 | match | 7.129508e-05 | 3.534559e-05 | 4.799239e-05 | 0.0003935311 | 0 |
| C253 | D | M19 | P01 | match | 5.867934e-05 | 2.859093e-05 | 3.884142e-05 | 0.0002386399 | 0 |
| C254 | D | M19 | P01 | match | 0.0001550605 | 7.457084e-05 | 1.40556e-05 | 0.0004703032 | 0 |
| C255 | D | M19 | P01 | match | 7.732525e-05 | 3.106399e-05 | -2.279896e-05 | 0.0002622125 | 0 |
| C256 | D | M19 | P01 | match | 0.0003340926 | 0.0001414363 | 0.0001256331 | 0.001512678 | 0 |
| C257 | D | M19 | P01 | difference | 7.393964e-05 | 2.852822e-05 | -4.952517e-05 | 0.0002777865 | 0 |
| C258 | D | M19 | P01 | match | 0.006627649 | 0.002463499 | 0.003226538 | 0.02586758 | 0 |
| C259 | D | M23 | P01 | match | undefined | undefined | undefined | undefined | undefined (zero) |
