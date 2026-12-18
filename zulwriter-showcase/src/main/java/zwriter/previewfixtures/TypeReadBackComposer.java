package zwriter.previewfixtures;

import java.math.BigDecimal;

import org.zkoss.zk.ui.Component;
import org.zkoss.zk.ui.select.SelectorComposer;
import org.zkoss.zk.ui.select.annotation.Listen;
import org.zkoss.zk.ui.select.annotation.Wire;
import org.zkoss.zul.Decimalbox;
import org.zkoss.zul.Label;

/**
 * Composer for {@code preview-fixtures/type-read-back.zul}: three amount fields that each answer a
 * typed value differently. {@code #dropped} sets its value back to null, like a ViewModel that
 * throws the value away; {@code #formatted} replaces it with the same number at two decimals.
 */
public class TypeReadBackComposer extends SelectorComposer<Component> {

    private static final long serialVersionUID = 1L;

    @Wire
    private Decimalbox formatted;

    @Wire
    private Decimalbox dropped;

    @Wire
    private Label total;

    @Listen("onChange = #formatted")
    public void formattedChanged() {
        formatted.setValue(formatted.getValue().setScale(2));
        total.setValue("total: " + formatted.getValue());
    }

    @Listen("onChange = #dropped")
    public void droppedChanged() {
        dropped.setValue((BigDecimal) null);
        total.setValue("total: 0");
    }
}
